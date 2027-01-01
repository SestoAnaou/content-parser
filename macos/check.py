"""Exercise the exact app bundle, not the development server."""

import json
import plistlib
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
import time
import httpx

project = Path(__file__).resolve().parents[1]
app = Path(sys.argv[1] if len(sys.argv) > 1 else "dist/拾页.app").resolve()
engine = app / "Contents/Resources/engine/ShiyeEngine"

with TemporaryDirectory() as tmp:
    env = dict(HOME=tmp, PARSER_DATA=tmp, LANG="en_US.UTF-8", PATH="/usr/bin:/bin")
    child = subprocess.Popen(
        [engine], cwd=tmp, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env
    )
    try:
        port, session = child.stdout.readline().decode().strip().split()
        url = "http://127.0.0.1:" + port
        client = httpx.Client(base_url=url, trust_env=False, timeout=15)
        assert client.get("/api/items").status_code == 403
        assert client.get("/", headers={"x-shiye-session": session}).is_success
        status = client.get("/api/status").json()
        version = json.loads((project / "desktop/package.json").read_text())["version"]
        info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
        assert status["version"] == version == info["CFBundleShortVersionString"]
        assert status["ocr_engine"] == "Apple Vision"
        assert status["youtube_backend"] and not status["fake_ip_seen"]
        assert (app / "Contents/Resources/Licenses/yt-dlp/LICENSE").is_file()
        print(status, flush=True)
        for js in ("app", "common", "detail", "desktop"):
            r = client.get("/static/" + js + ".js")
            print(js, r.status_code, r.headers.get("content-type"))
        assert client.get("/api/items").json() == []
        wav = project / "models/sensevoice/zh.wav"
        ffmpeg = next(
            (engine.parent / "_internal/imageio_ffmpeg/binaries").glob("ffmpeg-*")
        )
        src = Path(tmp) / "test.mp4"
        subprocess.run(
            [
                ffmpeg,
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=360x240:rate=15:duration=5.59",
                "-i",
                wav,
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                "-shortest",
                src,
            ],
            check=True,
        )
        for cache in (False, True):
            job = (
                client.post(
                    "/api/jobs",
                    files={"file": ("test.mp4", src.read_bytes())},
                    data={"keep": "true"},
                )
                .raise_for_status()
                .json()
            )
            for _ in range(300):
                if job["status"] not in ("running", "queued"):
                    break
                time.sleep(0.1)
                job = client.get("/api/jobs/" + job["id"]).json()
            print(job, flush=True)
            assert job["status"] == "done" and job["cached"] == cache
        item = client.get("/api/items/" + job["item_id"]).json()
        assert (
            item["transcript"] and item["assets"]["frames"] and item["assets"]["sheet"]
        )
        assert client.get(item["assets"]["original"]).content == src.read_bytes()
        assert "## 转写" in client.get("/api/export?ids=" + item["id"]).text
        assert client.get("/api/overview").json()["counts"]["local"] == 1
        print(
            "Bundle video, ASR, frames, cache, playback source, export and access checks passed"
        )
        if "--online" in sys.argv:
            for sample in (
                "https://v.douyin.com/xtSAQe48Lfw/",
                "https://v.douyin.com/c43R4sBgDZo/",
            ):
                j = (
                    client.post("/api/jobs", data={"text": sample})
                    .raise_for_status()
                    .json()
                )
                for _ in range(600):
                    if j["status"] not in ("queued", "running"):
                        break
                    time.sleep(0.2)
                    j = client.get("/api/jobs/" + j["id"]).json()
                print(j, flush=True)
                assert j["status"] == "done"
                x = client.get("/api/items/" + j["item_id"]).json()
                if "xtSA" in sample:
                    assert x["transcript"] and x["assets"]["frames"]
                else:
                    assert len(x["assets"]["images"]) == 8 and len(x["image_text"]) == 8
    finally:
        child.stdin.close()
        child.wait(timeout=10)
