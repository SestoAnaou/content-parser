"""Cross-platform desktop behaviour independent of an installed GUI."""

import os
import subprocess
import sys
import threading
from pathlib import Path

import httpx

from parserapp import jobs


def test_refresh_preserves_original_without_hard_links(tmp_path, monkeypatch):
    def process(item, folder, keep, stage, check):
        item["assets"] = {"images": [], "frames": []}
        if keep:
            (folder / "original.wav").write_bytes(b"original")
            item["assets"]["original"] = "original.wav"

    def unavailable(*args):
        raise OSError("Hard links unavailable")

    monkeypatch.setattr(jobs.media, "process", process)
    monkeypatch.setattr(Path, "hardlink_to", unavailable)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    queue = jobs.Queue(tmp_path)
    try:
        for keep in (True, False):
            src = tmp_path / "input.wav"
            src.write_bytes(b"input")
            job = jobs.Job(
                jobs.Source(
                    file=src, digest="same", name="input.wav", keep=keep, force=True
                )
            )
            queue.run(job)
            assert job.status == "done", job.error
            saved = queue.lib.read(job.item_id)
            assert (
                queue.assets / saved["asset_dir"] / "original.wav"
            ).read_bytes() == b"original"
    finally:
        queue.pool.shutdown()


def test_engine_session_closes_with_parent(tmp_path):
    env = dict(os.environ, PARSER_DATA=str(tmp_path / "临时资料"), PARSER_OCR="0")
    env.pop("OPENAI_API_KEY", None)
    with subprocess.Popen(
        [sys.executable, "-m", "parserapp.desktop_engine"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env=env,
    ) as child:
        timeout = threading.Timer(30, child.kill)
        timeout.start()
        try:
            port, ticket = child.stdout.readline().decode().split()
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}", trust_env=False
            ) as client:
                assert client.get("/api/status").status_code == 403
                assert client.get("/", headers={"X-Shiye-Session": ticket}).is_success
                assert client.get("/api/status").json()["desktop"]
                assert client.get("/api/items").json() == []
            child.stdin.close()
            assert child.wait(timeout=10) == 0
        finally:
            timeout.cancel()
            if child.poll() is None:
                child.kill()
