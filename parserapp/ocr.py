"""Offline OCR via Apple Vision or an isolated RapidOCR helper. Never pass arbitrary strings to a shell."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Callable

BINARY = Path(
    os.getenv(
        "PARSER_OCR_BIN", Path(__file__).resolve().parents[1] / ".venv/bin/content-ocr"
    )
)


def provider() -> str:
    if os.getenv("PARSER_OCR") == "0" or not BINARY.is_file():
        return ""
    return "Apple Vision" if sys.platform == "darwin" else "RapidOCR"


def extract(item: dict, folder: Path, stage: Callable, check: Callable):
    pictures = item["assets"].get("images") or []
    if not pictures or not provider():
        return
    stage("transcribe")
    try:
        with subprocess.Popen(
            [str(BINARY), *[str(folder / p) for p in pictures]],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"),
        ) as proc:
            end = time.monotonic() + 90
            try:
                while True:
                    check()
                    try:
                        output, _ = proc.communicate(timeout=0.3)
                        break
                    except subprocess.TimeoutExpired:
                        if time.monotonic() > end:
                            raise ValueError()
            finally:
                if proc.poll() is None:
                    proc.kill()
        rows = [json.loads(line) for line in output.decode().splitlines()]
        if (
            proc.returncode
            or len(rows) != len(pictures)
            or any(
                not isinstance(row, list)
                or not all(isinstance(line, str) for line in row)
                for row in rows
            )
        ):
            raise ValueError()
        item["image_text"] = ["\n".join(row)[:10000] for row in rows]
        if not any(item["image_text"]):
            raise ValueError()
    except (ValueError, OSError):
        item["warnings"].append("本机未识别出图片文字，已保留原图和平台文案。")
