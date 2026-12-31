"""Build a portable Windows archive or a Debian package on the target x64 OS."""

from __future__ import annotations

import json
import platform
import shutil
import subprocess
import sys
import tempfile
from importlib import metadata
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.download_model import FILES, verify

WIN = sys.platform == "win32"
SYSTEM = "win32" if WIN else "linux"
VERSION = json.loads((ROOT / "desktop/package.json").read_text())["version"]
ELECTRON = "45.8.3"
DIGESTS = {
    "win32": "ecd177071a451c969516cc945187ea1c9dcd5c95804c852081e8d36a994c7600",
    "linux": "274b637d90afc70e027efac2423161769b4ccc953c3af248d0287af6e6fe5d4c",
}
OUT = ROOT / "dist" / "desktop"


def run(*args):
    subprocess.run(args, check=True, cwd=ROOT)


def runtime(work, app):
    name = f"electron-v{ELECTRON}-{SYSTEM}-x64.zip"
    archive = work / name
    run(
        "curl",
        "-fsSL",
        "--proto",
        "=https",
        "--retry",
        "3",
        "--max-time",
        "600",
        "-o",
        archive,
        f"https://github.com/electron/electron/releases/download/v{ELECTRON}/{name}",
    )
    verify(archive, DIGESTS[SYSTEM])
    with ZipFile(archive) as z:
        for member in z.infolist():
            path = Path(z.extract(member, app))
            if not WIN and (member.external_attr >> 16) & 0o111:
                path.chmod(0o755)
    (app / "resources/default_app.asar").unlink(missing_ok=True)
    (app / ("electron.exe" if WIN else "electron")).rename(
        app / ("Shiye.exe" if WIN else "shiye")
    )
    ui = app / "resources/app"
    ui.mkdir()
    for name in ("main.cjs", "preload.cjs", "package.json"):
        shutil.copy2(ROOT / "desktop" / name, ui)
    icon = Image.new("RGBA", (400, 400))
    pen = ImageDraw.Draw(icon)
    pen.rounded_rectangle((0, 0, 399, 399), radius=112, fill="#315ee9")
    for y in (260, 200):
        pen.line(
            [(80, y), (200, y + 60), (320, y)], fill="#bdd8ff", width=25, joint="curve"
        )
    pen.polygon([(67, 140), (200, 73), (333, 140), (200, 207)], fill="white")
    icon = icon.resize((256, 256), Image.Resampling.LANCZOS)
    icon.save(ui / "shiye.png")
    if WIN:
        from PyInstaller.utils.win32.icon import CopyIcons_FromIco

        icon.save(work / "shiye.ico")
        CopyIcons_FromIco(str(app / "Shiye.exe"), [str(work / "shiye.ico")])


def engine(work, app):
    res = app / "resources"
    run(
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--onedir",
        "--name",
        "ShiyeEngine",
        "--paths",
        ROOT,
        "--specpath",
        work,
        "--workpath",
        work / "freeze",
        "--distpath",
        work / "runtime",
        "--collect-submodules",
        "parserapp.adapters",
        "--collect-binaries",
        "sherpa_onnx",
        "--collect-binaries",
        "imageio_ffmpeg",
        "--hidden-import",
        "uvicorn.protocols.http.h11_impl",
        "--hidden-import",
        "uvicorn.loops.asyncio",
        "--exclude-module",
        "playwright",
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "faster_whisper",
        "--exclude-module",
        "tkinter",
        "parserapp/desktop_engine.py",
    )
    (work / "runtime/ShiyeEngine").rename(res / "engine")
    internal = res / "engine/_internal"
    static = internal / "static"
    static.mkdir()
    for path in (ROOT / "static").iterdir():
        if (
            path.suffix in (".js", ".css", ".html", ".svg")
            or path.name == "messages.json"
        ):
            shutil.copy2(path, static)
    model = res / "models/sensevoice"
    model.mkdir(parents=True)
    for name in ("tokens.txt", "model.int8.onnx"):
        src = ROOT / "models/sensevoice" / name
        verify(src, FILES[name])
        shutil.copy2(src, model)
    licenses = res / "Licenses"
    shutil.copytree(ROOT / "macos/notices", licenses)
    prefix = Path(sys.base_prefix)
    lib = prefix / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}"
    python_license = (prefix if WIN else lib) / "LICENSE.txt"
    if not python_license.exists():
        import sysconfig

        python_license = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    shutil.copy2(python_license, licenses / "Python.txt")
    for dist in metadata.distributions():
        for path in dist.files or ():
            if ".dist-info/" in str(path) and path.name.upper().startswith(
                ("LICENSE", "NOTICE", "COPYING")
            ):
                dest = licenses / dist.metadata["Name"] / path.name
                dest.parent.mkdir(exist_ok=True)
                shutil.copyfile(dist.locate_file(path), dest)
    ffmpeg = next((internal / "imageio_ffmpeg/binaries").glob("ffmpeg-*"))
    (licenses / "FFmpeg-build.txt").write_bytes(
        subprocess.check_output([ffmpeg, "-version"])
    )
    for path in app.rglob("*"):
        if path.is_symlink() and not path.resolve(strict=True).is_relative_to(app):
            raise ValueError(f"External link: {path}")
        if (
            path.suffix in (".db", ".sqlite", ".sqlite3", ".log", ".wav")
            or "任务书" in path.name
        ):
            raise ValueError(f"Unexpected resource: {path}")


def deb(package, app):
    control = package / "DEBIAN"
    control.mkdir()
    (control / "control").write_text(
        f"""Package: shiye
Version: {VERSION}
Section: utils
Priority: optional
Architecture: amd64
Maintainer: SestoAnaou <SestoAnaou@users.noreply.github.com>
Homepage: https://github.com/SestoAnaou/content-parser
Depends: libc6 (>= 2.39), libgtk-3-0t64 | libgtk-3-0, libnss3, libxss1, libasound2t64 | libasound2, libgbm1, libxkbcommon0, libx11-xcb1, libdrm2, libxtst6, libnotify4, libatspi2.0-0t64 | libatspi2.0-0, libatk-bridge2.0-0t64 | libatk-bridge2.0-0, libxdamage1, libxrandr2, libcups2t64 | libcups2, xdg-utils
Recommends: fonts-noto-cjk
Description: Shiye - local media transcription and searchable notes
 Import public links and local media, extract keyframes, and export notes.
""",
        encoding="utf-8",
    )
    entry = package / "usr/share/applications/shiye.desktop"
    entry.parent.mkdir(parents=True)
    entry.write_text(
        """[Desktop Entry]
Type=Application
Name=Shiye
Name[zh_CN]=拾页
Exec=/opt/shiye/shiye
Icon=shiye
Terminal=false
Categories=AudioVideo;Utility;
StartupWMClass=Shiye
""",
        encoding="utf-8",
    )
    icons = package / "usr/share/icons/hicolor/256x256/apps"
    icons.mkdir(parents=True)
    shutil.copy2(app / "resources/app/shiye.png", icons)
    bin_dir = package / "usr/bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "shiye").symlink_to("/opt/shiye/shiye")
    # Install only the verified Chromium sandbox helper with its required mode.
    (app / "chrome-sandbox").chmod(0o4755)
    run(
        "dpkg-deb",
        "--root-owner-group",
        "-Zxz",
        "-z2",
        "--build",
        package,
        OUT / f"Shiye-{VERSION}-Linux-amd64.deb",
    )


def main():
    if sys.platform not in ("win32", "linux") or platform.machine().lower() not in (
        "amd64",
        "x86_64",
    ):
        raise SystemExit("Build on Windows or Linux x64.")
    OUT.mkdir(parents=True, exist_ok=True)
    (ROOT / "build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as folder:
        work = Path(folder)
        package = work / "package"
        app = package / ("Shiye" if WIN else "opt/shiye")
        app.mkdir(parents=True)
        runtime(work, app)
        engine(work, app)
        if WIN:
            shutil.make_archive(
                str(OUT / f"Shiye-{VERSION}-Windows-x64"), "zip", package, "Shiye"
            )
        else:
            deb(package, app)


if __name__ == "__main__":
    main()
