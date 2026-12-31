"""Explicitly install speech recognition weights. Never called on app startup."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1] / "models"
NAME = "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17"
URL = (
    f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{NAME}.tar.bz2"
)
DIGEST = "7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e"
MIRROR = "https://hf-mirror.com/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main/"
FILES = {
    "tokens.txt": "f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc",
    "LICENSE": "221c6df10b0931a5629adad671ea48fb7747e034c414b6d2bfa275bc3dd4ea17",
    "test_wavs/zh.wav": "b77f1794fe374a0ba1ee1dc458bfaf9349496cbbfc32780c50ba3c5a7ad8e373",
    "test_wavs/en.wav": "eb1eb008904465b74c304aad8342e8c7d3c6e61ffe9f66adcaca9cf0f76a93f4",
    "model.int8.onnx": "c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51",
}


def verify(path: Path, digest: str) -> None:
    if not path.is_file():
        raise SystemExit(f"{path.name} 下载失败，请检查网络或切换下载源。")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise SystemExit(f"{path.name} SHA256 校验失败，请重新下载。")


def download(url: str, output: Path) -> None:
    print("下载", output.name, flush=True)
    result = subprocess.run(
        [
            "curl",
            "-fLS",
            "--proto",
            "=https",
            "--max-filesize",
            "240000000",
            "--retry",
            "2",
            "--connect-timeout",
            "15",
            "--max-time",
            "600",
            "-o",
            str(output),
            url,
        ]
    )
    if result.returncode:
        raise SystemExit("下载失败，请检查网络或切换下载源（--mirror）。")


def sensevoice(archive: Path | None, mirror: bool) -> None:
    dest = ROOT / "sensevoice"
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        tmp = Path(tmp)
        if mirror:
            for filename, digest in FILES.items():
                output = tmp / Path(filename).name
                download(MIRROR + filename, output)
                verify(output, digest)
        else:
            if archive is None:
                archive = tmp / "model.tar.bz2"
                download(URL, archive)
            verify(archive, DIGEST)
            with tarfile.open(archive, "r:bz2") as tf:
                for name in FILES:
                    member = NAME + "/" + name
                    if member not in tf.getnames() and name not in (
                        "tokens.txt",
                        "model.int8.onnx",
                    ):
                        continue
                    with (
                        tf.extractfile(member) as src,
                        (tmp / Path(name).name).open("wb") as out,
                    ):
                        shutil.copyfileobj(src, out)
        dest.mkdir(exist_ok=True)
        for name in FILES:
            output = tmp / Path(name).name
            if output.exists():
                output.replace(dest / output.name)
    print("SenseVoiceSmall 已安装", dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--archive", type=Path, help="已下载的官方 SenseVoice 压缩包路径"
    )
    group.add_argument(
        "--mirror", action="store_true", help="从 HF 镜像下载并校验各文件"
    )
    group.add_argument(
        "--whisper", action="store_true", help="改为下载 faster-whisper base.en"
    )
    args = parser.parse_args()
    ROOT.mkdir(exist_ok=True)
    if args.whisper:
        from faster_whisper.utils import download_model

        download_model("base.en", output_dir=str(ROOT / "whisper"))
    else:
        sensevoice(args.archive, args.mirror)
