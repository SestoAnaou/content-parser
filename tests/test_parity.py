import json
from pathlib import Path
from unittest.mock import patch

from parserapp import main, ocr

ROOT = Path(__file__).resolve().parents[1]


def test_shared_version():
    version = json.loads((ROOT / "desktop/package.json").read_text())["version"]
    assert main.status()["version"] == version
    for path in ("README.md", "desktop/RELEASE.md"):
        content = (ROOT / path).read_text(encoding="utf-8")
        for package in ("Linux-amd64.deb", "Windows-x64.zip", "macOS-arm64.dmg"):
            assert f"Shiye-{version}-{package}" in content


def test_unavailable_or_disabled_ocr(tmp_path, monkeypatch):
    worker = tmp_path / "content-ocr"
    monkeypatch.setattr(ocr, "BINARY", worker)
    assert not main.status()["ocr"]
    worker.touch()
    monkeypatch.setenv("PARSER_OCR", "0")
    assert not main.status()["ocr_engine"]
    with patch.object(ocr.subprocess, "Popen") as call:
        ocr.extract({"assets": {"images": ["example.jpg"]}}, tmp_path, None, None)
        call.assert_not_called()


def test_ocr_failure_keeps_image_order_and_reports_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(ocr, "BINARY", Path(__file__))
    monkeypatch.setenv("PARSER_OCR", "1")
    item = {"assets": {"images": ["a.jpg", "b.jpg"]}, "warnings": []}
    with patch.object(ocr.subprocess, "Popen") as call:
        proc = call.return_value.__enter__.return_value
        proc.returncode = 0
        proc.communicate.return_value = (b'[]\n["SHIYE 2026"]\n', None)
        ocr.extract(item, tmp_path, lambda _: None, lambda: None)
        assert item["image_text"] == ["", "SHIYE 2026"]
        assert not item["warnings"]
        proc.communicate.return_value = (b'["incomplete"]\n', None)
        ocr.extract(item, tmp_path, lambda _: None, lambda: None)
        assert item["warnings"]
        assert item["assets"]["images"] == ["a.jpg", "b.jpg"]
