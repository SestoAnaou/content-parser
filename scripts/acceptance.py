"""Explicit online end-to-end checks. Requires an already running server."""

import sys
import time
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import httpx

SAMPLES = {
    "douyin-video": "https://v.douyin.com/xtSAQe48Lfw/",
    "douyin-note": "https://v.douyin.com/c43R4sBgDZo/",
    "bilibili": "https://www.bilibili.com/video/BV1sT26zXErC",
    "web": "https://www.iana.org/help/example-domains",
    "youtube": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
    "x": "https://x.com/jack/status/20",
    "xhs": "https://www.xiaohongshu.com/explore/65ab03af000000002c00dd5c",
}
base = "http://127.0.0.1:" + os.getenv("PORT", "8765") + "/api/"


def run(name):
    with httpx.Client(base_url=base, trust_env=False, timeout=30) as client:
        for force in (True, False):
            if name in SAMPLES:
                response = client.post(
                    "jobs", data={"text": SAMPLES[name], "force": str(force)}
                )
            else:
                path = Path(name)
                with path.open("rb") as file:
                    response = client.post(
                        "jobs",
                        files={"file": (path.name, file)},
                        data={"force": str(force)},
                    )
            result = response.raise_for_status().json()
            while result["status"] in ("queued", "running"):
                time.sleep(0.2)
                result = client.get("jobs/" + result["id"]).raise_for_status().json()
            if result["status"] != "done":
                print(name, result, flush=True)
                return False
            item = client.get("items/" + result["item_id"]).raise_for_status().json()
            assets = item["assets"]
            print(
                name,
                result,
                "frames",
                len(assets["frames"]),
                "images",
                len(assets["images"]),
                "segments",
                len(item["transcript"]),
                "body",
                len(item["body"]),
                item["warnings"],
                flush=True,
            )
            if not force and not result["cached"]:
                return False
            if force:
                for url in [
                    *assets["images"],
                    *[v["path"] for v in assets["frames"]],
                    assets["sheet"],
                ]:
                    if url:
                        assert (
                            client.get(base.split("/api/")[0] + url)
                            .raise_for_status()
                            .content
                        )
                assert item["title"] and item["notes"]["summary"]
                if name == "douyin-note":
                    assert len(assets["images"]) == 8
                if name == "douyin-video":
                    assert item["transcript"] and assets["frames"] and assets["sheet"]
                md = (
                    client.get("export", params={"ids": item["id"]})
                    .raise_for_status()
                    .text
                )
                assert "## 转写" in md and "## 一句话结论" in md
        return True


if __name__ == "__main__":
    with ThreadPoolExecutor(2) as pool:
        outcomes = list(pool.map(run, sys.argv[1:] or SAMPLES))
    sys.exit(0 if all(outcomes) else 1)
