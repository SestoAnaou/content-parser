"""Offline codec and pipeline integration tests, with NO model download."""

import subprocess

import numpy as np
import pytest
from PIL import Image

from parserapp import media


def noop(*_):
    pass


def test_video_caption_keep_and_cleanup(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    subprocess.run(
        [
            media.imageio_ffmpeg.get_ffmpeg_exe(),
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:duration=2",
            "-f",
            "lavfi",
            "-i",
            "anullsrc",
            "-shortest",
            "-c:v",
            "mpeg4",
            str(source),
        ],
        check=True,
    )
    monkeypatch.setattr(
        media, "_recognize", lambda *_: pytest.fail("native subtitles ignored")
    )
    item = {
        "local_path": str(source),
        "transcript": [dict(start=0, end=2, text="字幕")],
    }
    stages = []
    out = tmp_path / "archive"
    media.process(item, out, True, stages.append, noop)
    assert stages == ["download", "transcribe", "frames"]
    assert item["transcript_source"] == "字幕"
    assets = item["assets"]
    assert [f["start"] for f in assets["frames"]] == [0, 1]
    assert (out / assets["original"]).read_bytes() == source.read_bytes()
    assert (out / assets["sheet"]).is_file()
    assert not any(p.is_dir() for p in out.iterdir())
    monkeypatch.setattr(media, "asr_ready", lambda: False)
    missing = dict(local_path=str(source))
    media.process(missing, tmp_path / "out", False, noop, noop)
    assert not missing["assets"]["original"] and missing["warnings"]


def test_bad_media_and_cancel(tmp_path):
    src = tmp_path / "fake.mp4"
    src.write_text("#EXTM3U\n#EXTINF:4,\nhttp://127.0.0.1/test.ts")
    with pytest.raises(ValueError, match="无法识别"):
        media.process(dict(local_path=str(src)), tmp_path / "out", False, noop, noop)

    def cancel():
        raise RuntimeError("取消")

    with pytest.raises(RuntimeError, match="取消"):
        media.process({}, tmp_path / "other", False, noop, cancel)


def test_parallel_images_in_order(tmp_path, monkeypatch):
    def fake(url, path, **kwargs):
        Image.new("RGB", (10, 10), url).save(path, format="PNG")

    monkeypatch.setattr(media.net, "download", fake)
    item = dict(images=["red", "blue"])
    media.process(item, tmp_path, False, noop, noop)
    images = item["assets"]["images"]
    assert len(images) == 2 and images[0] == item["assets"]["cover"]
    assert Image.open(tmp_path / images[0]).getpixel((0, 0)) == (255, 0, 0)
    assert Image.open(tmp_path / images[1]).getpixel((0, 0)) == (0, 0, 255)


def test_segments_cover_without_overlap():
    samples = np.ones(31 * 16000, dtype=np.int16)
    samples[9 * 16000 : 10 * 16000] = 0
    segments = list(media._segments(samples))
    assert segments[0][0] == 0 and segments[-1][1] == len(samples)
    assert 9 <= segments[0][1] / 16000 <= 10
    assert all(a[1] == b[0] for a, b in zip(segments, segments[1:]))
