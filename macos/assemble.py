"""Assemble a new .app from a clean allowlist. No user library or samples."""

import hashlib
import json
import importlib.metadata as metadata
import pathlib
import plistlib
import shutil
import sys
import subprocess

Path = pathlib.Path
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from scripts.download_model import FILES

version = json.loads((root / "desktop/package.json").read_text())["version"]
app = root / "build" / "stage" / "拾页.app"
contents = app / "Contents"
exe = contents / "MacOS"
res = contents / "Resources"
if app.exists():
    shutil.rmtree(app)
exe.mkdir(parents=True)
res.mkdir()
info = dict(
    CFBundleIdentifier="io.github.SestoAnaou.Shiye",
    CFBundleName="拾页",
    CFBundleDisplayName="拾页",
    CFBundleExecutable="Shiye",
    CFBundlePackageType="APPL",
    CFBundleShortVersionString=version,
    CFBundleVersion="5",
    CFBundleLocalizations=["zh-Hans", "en", "ja", "ko"],
    CFBundleIconFile="Shiye.icns",
    CFBundleDevelopmentRegion="zh_CN",
    LSMinimumSystemVersion="13.0",
    NSHighResolutionCapable=True,
    LSApplicationCategoryType="public.app-category.productivity",
    NSAppTransportSecurity={"NSAllowsLocalNetworking": True},
    NSHumanReadableCopyright="拾页 · 本地内容解析与知识库",
)
(contents / "Info.plist").write_bytes(plistlib.dumps(info))
shutil.copy2(root / "build/Shiye", exe / "Shiye")
shutil.copy2(root / "build/Shiye.icns", res / "Shiye.icns")
shutil.copy2(root / "build/content-ocr", res / "content-ocr")
shutil.copytree(root / "build/runtime/ShiyeEngine", res / "engine", symlinks=True)
static = res / "engine/_internal/static"
static.mkdir()
(static.parent / "desktop").mkdir()
shutil.copy2(root / "desktop/package.json", static.parent / "desktop")
for f in (root / "static").iterdir():
    if f.name == "messages.json" or f.suffix in (".html", ".js", ".css", ".svg"):
        shutil.copy2(f, static / f.name)
models = res / "models/sensevoice"
models.mkdir(parents=True)
for name in ("tokens.txt", "model.int8.onnx", "LICENSE"):
    f = root / "models/sensevoice" / name
    # Some upstream archives omit the link file. The full license is in Licenses/FunASR.txt.
    if name == "LICENSE" and not f.exists():
        continue
    with f.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != FILES[name]:
            raise SystemExit("Model digest mismatch: " + name)
    shutil.copy2(f, models / name)
licenses = res / "Licenses"
shutil.copytree(root / "macos/notices", licenses)
for dist in metadata.distributions():
    name = dist.metadata["Name"]
    if name.lower() in (
        "playwright",
        "ruff",
        "pytest",
        "pygments",
        "greenlet",
        "setuptools",
        "httpx2",
    ):
        continue
    for file in dist.files or []:
        if ".dist-info/" in str(file) and file.name.upper().startswith(
            ("LICENSE", "COPYING", "NOTICE")
        ):
            target = licenses / name / file.name
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(dist.locate_file(file), target)
python_license = (
    Path(sys.base_prefix)
    / "lib"
    / ("python%d.%d" % sys.version_info[:2])
    / "LICENSE.txt"
)
if python_license.exists():
    shutil.copyfile(python_license, licenses / "Python.txt")
ffmpeg = next((res / "engine/_internal/imageio_ffmpeg/binaries").glob("ffmpeg-*"))
(licenses / "FFmpeg-build.txt").write_bytes(
    subprocess.check_output([ffmpeg, "-version"])
)
for f in app.rglob("*"):
    if f.is_symlink() and not f.resolve(strict=True).is_relative_to(app):
        raise SystemExit("External link: " + str(f))
    if f.suffix in (".sqlite3", ".wav", ".db", ".log") or "任务书" in f.name:
        raise SystemExit("Unexpected file: " + str(f))
print(app)
