from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event, RLock
from time import monotonic
from uuid import uuid4
import shutil
import hashlib
import re
from . import adapters, media, ocr
from .library import Library
from .notes import summarize


class Cancelled(Exception):
    pass


@dataclass
class Source:
    text: str = ""
    file: Path | None = None
    name: str = ""
    digest: str = ""
    keep: bool = False
    force: bool = False


@dataclass
class Job:
    source: Source
    id: str = field(default_factory=lambda: uuid4().hex)
    status: str = "queued"
    stage: str = "identify"
    platform: str = ""
    error: str = ""
    item_id: str = ""
    cached: bool = False
    start: float = field(default_factory=monotonic)
    since: float = field(default_factory=monotonic)
    end: float = 0
    timings: dict = field(default_factory=dict)
    stop: Event = field(default_factory=Event)
    lock: RLock = field(default_factory=RLock)

    def check(self):
        if self.stop.is_set():
            raise Cancelled()

    def advance(self, stage):
        with self.lock:
            self.check()
            now = monotonic()
            self.timings[self.stage] = (
                self.timings.get(self.stage, 0) + now - self.since
            )
            self.stage, self.since = stage, now

    def view(self):
        with self.lock:
            now = self.end or monotonic()
            times = self.timings.copy()
            times[self.stage] = times.get(self.stage, 0) + now - self.since
            return dict(
                id=self.id,
                status=self.status,
                platform=self.platform,
                stage=self.stage,
                timings={k: round(v, 3) for k, v in times.items()},
                elapsed=round(now - self.start, 3),
                cached=self.cached,
                item_id=self.item_id,
                error=self.error,
            )


def key(platform: str, content_id: str):
    return hashlib.sha256((platform + ":" + content_id).encode()).hexdigest()[:32]


class Queue:
    def __init__(self, root: Path):
        self.lib = Library(root)
        self.root = root
        self.assets = root / "media"
        self.assets.mkdir(exist_ok=True)
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="parse")
        self.jobs = {}
        self.lock = RLock()
        self.locks = [RLock() for _ in range(64)]

    def submit(self, src: Source):
        job = Job(src)
        with self.lock:
            if len(self.jobs) >= 250:
                for k, j in list(self.jobs.items()):
                    if j.end:
                        del self.jobs[k]
                    if len(self.jobs) < 200:
                        break
            if len(self.jobs) >= 250:
                if src.file:
                    src.file.unlink(missing_ok=True)
                raise ValueError("队列已满，请稍后重试")
            self.jobs[job.id] = job
            self.pool.submit(self.run, job)
        return job

    def hit(self, j, alias):
        if not j.source.force and (found := self.lib.cached(alias)):
            if j.source.keep and not self.lib.read(found)["assets"].get("original"):
                return False
            j.check()
            j.cached, j.item_id = True, found
            return True
        return False

    def parse(self, j: Job, folder: Path):
        s = j.source
        if s.file:
            platform, cid, url = "local", s.digest, ""
        else:
            platform, cid, url = adapters.identify(s.text, resolve=False)
        j.platform = platform
        source_url = url.split("?")[0] if platform == "xhs" else url
        alias = key(platform, cid) if s.file else key("alias", url)
        if self.hit(j, alias):
            return
        if not s.file:
            platform, cid, url = adapters.identify(s.text)
            j.platform = platform
        item_id = key(platform, cid)
        lock = self.locks[int(item_id[:2], 16) % len(self.locks)]
        while not lock.acquire(timeout=0.2):
            j.check()
        try:
            j.check()
            if self.hit(j, item_id):
                return
            j.advance("fetch")
            folder.mkdir()
            item = dict(
                title="",
                author="",
                published="",
                duration=0,
                stats={},
                body="",
                transcript=[],
                chapters=[],
                images=[],
                warnings=[],
                assets={},
            )
            if s.file:
                item.update(
                    title=Path(s.name).stem,
                    local_path=str(s.file),
                    raw={"filename": s.name, "sha256": cid},
                )
            else:
                item.update(adapters.fetch(platform, cid, url))
            if platform == "xhs":
                url = url.split("?")[0]
            item.update(
                id=item_id,
                platform=platform,
                content_id=cid,
                url=url,
                source_url=source_url,
            )
            if not item.get("title"):
                item["title"] = (item.get("body") or "")[:68] or s.name or url
            j.check()
            media.process(item, folder, s.keep, j.advance, j.check)
            if not (
                item.get("body")
                or item.get("transcript")
                or item["assets"].get("images")
                or item["assets"].get("frames")
                or s.file
            ):
                raise ValueError("未获得正文、字幕或可用媒体，请检查来源是否公开")
            for k in (
                "video_url",
                "audio_url",
                "headers",
                "images",
                "cover",
                "local_path",
            ):
                item.pop(k, None)
            ocr.extract(item, folder, j.advance, j.check)

            def public(path):
                if not path:
                    return ""
                if Path(path).name != path or not (folder / path).is_file():
                    raise ValueError("媒体文件路径无效")
                return f"/media/{folder.name}/{path}"

            a = item["assets"]
            for k in ("original", "sheet", "cover", "audio"):
                a[k] = public(a.get(k))
            a["images"] = [public(p) for p in a.get("images", [])]
            for f in a.get("frames", []):
                f["path"] = public(f["path"])
            j.advance("summarize")
            item["notes"] = summarize(item)
            j.advance("save")
            old = self.lib.read(item_id)
            item["asset_dir"] = folder.name
            item["timings"] = j.view()["timings"]
            if old and not s.keep:
                # A refresh should never silently discard a previously retained original.
                for k in ("original", "audio"):
                    prior = old.get("assets", {}).get(k)
                    if prior:
                        old_file = self.assets / old["asset_dir"] / Path(prior).name
                        if old_file.is_file():
                            target = folder / old_file.name
                            try:
                                target.hardlink_to(old_file)
                            except OSError:
                                # Some removable and network volumes do not support hard links.
                                shutil.copyfile(old_file, target)
                            a[k] = public(old_file.name)
            self.lib.save(item, [alias, item_id])
            j.item_id = item_id
            if old and re.fullmatch("[0-9a-f]{32}", old.get("asset_dir", "")):
                shutil.rmtree(self.assets / old["asset_dir"], ignore_errors=True)
        finally:
            lock.release()

    def run(self, j: Job):
        folder = self.assets / j.id
        j.status = "running"
        status = "done"
        try:
            self.parse(j, folder)
        except Exception as e:
            status = "cancelled" if j.stop.is_set() else "failed"
            j.error = (
                "任务已取消"
                if status == "cancelled"
                else (str(e)[:400] or type(e).__name__)
            )
        finally:
            if j.source.file:
                j.source.file.unlink(missing_ok=True)
            if not j.item_id:
                shutil.rmtree(folder, ignore_errors=True)
            with j.lock:
                j.status = status
                j.end = monotonic()
