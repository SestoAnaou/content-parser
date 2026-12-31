"""Verify a packaged OCR binary through the parsing queue, without a live site."""

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from parserapp import jobs, notes, ocr


def check(binary):
    sample = ROOT / "tests/fixtures/ocr.png"

    def download(url, dest, *args, **kwargs):
        if url.endswith("blank"):
            Image.new("RGB", (300, 80), "white").save(dest, "PNG")
        else:
            dest.write_bytes(sample.read_bytes())

    item = {
        "images": ["https://example.org/blank", "https://example.org/sample"],
        "title": "Image sequence",
        "article_host": "example.org",
    }
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.dict(os.environ, {"PARSER_OCR": "1", "OPENAI_API_KEY": ""}),
        patch.object(ocr, "BINARY", binary),
        patch.object(jobs.adapters, "fetch", return_value=item),
        patch.object(jobs.media.net, "article_image", side_effect=download),
    ):
        queue = jobs.Queue(Path(tmp) / "临时笔记")
        try:
            job = jobs.Job(jobs.Source(text="https://example.org/ocr-test"))
            queue.run(job)
            assert job.status == "done", job.error
            saved = queue.lib.read(job.item_id)
            assert "image_text" in saved, saved["warnings"]
            first, second = saved["image_text"]
            normalized = "".join(second.upper().split())
            assert (
                not first and "文字识别" in normalized and "SHIYE2026" in normalized
            ), saved["image_text"]
            assert queue.lib.search(q="文字识别")[0]["id"] == job.item_id
            assert "文字识别" in notes.markdown(saved) and "文字识别" in str(
                saved["notes"]
            )
            print(ocr.provider(), "OCR, image order, indexing, notes and export passed")
        finally:
            queue.pool.shutdown()


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve(strict=True))
