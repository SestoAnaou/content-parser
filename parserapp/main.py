import hashlib
import json
import secrets
import os
from pathlib import Path
from uuid import uuid4
from .notes import Notes
from fastapi import FastAPI, HTTPException, Form, File, UploadFile, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel
from . import adapters, media, net, notes, ocr
from .adapters import youtube
from .jobs import Queue, Source
from .library import dump

ROOT = Path(__file__).resolve().parents[1]
VERSION = json.loads((ROOT / "desktop/package.json").read_text(encoding="utf-8"))["version"]
LIMIT = 200 * 1024**2
EXT = set(
    "mp4 m4v mov mkv webm avi flv ts mpeg mpg mp3 wav aac m4a flac ogg opus wma aiff caf amr".split()
)
queue = Queue(Path(os.getenv("PARSER_DATA", ROOT / "data")).resolve())
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.middleware("http")
async def protect(request: Request, call_next):
    session = os.getenv("PARSER_SESSION")
    if session:
        ticket = request.headers.get("x-shiye-session", "")
        cookie = request.cookies.get("shiye", "")
        if not secrets.compare_digest(session.encode(), (ticket or cookie).encode()):
            return JSONResponse({"detail": "请从拾页应用内访问"}, 403)
    origin = request.headers.get("origin")
    if (
        origin and origin != "http://" + request.headers.get("host", "")
    ) or request.headers.get("sec-fetch-site") == "cross-site":
        return JSONResponse({"detail": "仅允许本地同源请求"}, 403)
    total = request.headers.get("content-length", "0")
    if (
        not total.isdecimal()
        or len(total) > 12
        or int(total) > LIMIT + 65536
        or "transfer-encoding" in request.headers
    ):
        return JSONResponse({"detail": "请上传 200 MB 以内的文件"}, 413)
    if request.method == "PATCH" and int(total) > 1024 * 1024:
        return JSONResponse({"detail": "笔记过长"}, 413)
    r = await call_next(request)
    if session and ticket:
        r.set_cookie("shiye", session, httponly=True, samesite="strict", path="/")
    r.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            "Cache-Control": "no-store",
        }
    )
    return r


@app.exception_handler(ValueError)
async def invalid(request, exc):
    return JSONResponse({"detail": str(exc)[:300]}, 400)


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/status")
def status():
    extractor = youtube.backend()
    return dict(
        fake_ip_seen=net.fake_ip_seen.is_set(),
        system_proxy_seen=net.system_proxy_seen.is_set(),
        youtube_backend=extractor.VERSION if extractor else None,
        asr=media.asr_ready(),
        llm=notes.configured(),
        version=VERSION,
        ocr=bool(ocr.provider()),
        ocr_engine=ocr.provider(),
        desktop=bool(os.getenv("PARSER_SESSION")),
    )


@app.get("/api/jobs")
def tasks():
    with queue.lock:
        jobs = list(queue.jobs.values())
    return [
        dict(j.view(), name=j.source.name or j.source.text[:120])
        for j in reversed(jobs)
    ]


@app.get("/api/overview")
def overview():
    with queue.lib.connect() as db:
        rows = db.execute(
            "SELECT platform, count(*),sum(json_extract(data,'$.favorite')) FROM items GROUP BY platform"
        ).fetchall()
    return dict(
        counts={r[0]: r[1] for r in rows}, favorites=sum(r[2] or 0 for r in rows)
    )


@app.get("/api/identify")
def identify(text: str):
    p, c, u = adapters.identify(text[:16000], resolve=False)
    return dict(platform=p, content_id=c, url=u)


@app.post("/api/jobs")
def submit(
    text: str = Form(""),
    file: UploadFile | None = File(None),
    keep: bool = Form(False),
    force: bool = Form(False),
):
    src = Source(text=text.strip(), keep=keep, force=force)
    if file:
        src.name = Path(file.filename or "").name
        ext = Path(src.name).suffix.lower()
        if ext[1:] not in EXT:
            raise ValueError("请上传常见音视频文件，如 MP4、MOV、MP3、WAV")
        if not file.size or file.size > LIMIT:
            raise ValueError("文件为空或超过 200 MB")
        src.file = queue.root / (uuid4().hex + ext)
        sha = hashlib.sha256()
        try:
            with src.file.open("xb") as out:
                while b := file.file.read(1024**2):
                    sha.update(b)
                    out.write(b)
            src.digest = sha.hexdigest()
        except Exception:
            src.file.unlink(missing_ok=True)
            raise
    elif not src.text or len(src.text) > 16000:
        raise ValueError("请粘贴 16000 字以内的链接或分享文案")
    return queue.submit(src).view()


def lookup(id):
    if id not in queue.jobs:
        raise HTTPException(404, "任务不存在或已过期，请重新提交")
    return queue.jobs[id]


@app.get("/api/jobs/{id}")
def job(id: str):
    return lookup(id).view()


@app.post("/api/jobs/{id}/cancel")
def cancel(id: str):
    j = lookup(id)
    if j.stage != "save":
        j.stop.set()
    return j.view()


@app.post("/api/jobs/{id}/retry")
def retry(id: str):
    j = lookup(id)
    if j.source.file:
        raise ValueError("临时文件已清除，请重新选择本地文件")
    if not j.end:
        raise ValueError("任务仍在运行")
    return queue.submit(j.source).view()


@app.get("/api/items")
def items(
    q: str = "",
    platform: str = "",
    author: str = "",
    tag: str = "",
    date_from: str = "",
    date_to: str = "",
    favorite: bool = False,
):
    return queue.lib.search(q, platform, author, tag, date_from, date_to, favorite)


@app.get("/api/items/{id}")
def detail(id: str):
    item = queue.lib.read(id)
    if not item:
        raise HTTPException(404, "内容不存在")
    return item


class Patch(BaseModel):
    favorite: bool | None = None
    notes: Notes | None = None


@app.patch("/api/items/{id}")
def edit(id: str, patch: Patch):
    item = queue.lib.patch(id, patch.model_dump(exclude_none=True))
    if not item:
        raise HTTPException(404, "内容不存在")
    return item


@app.get("/api/export")
def export(ids: str, format: str = "md", lang: str = "zh"):
    keys = list(dict.fromkeys(ids.split(",")))
    if format not in ("md", "json") or len(keys) > 250:
        raise ValueError("请选择格式，每批最多导出 250 条")
    selected = [detail(k) for k in keys]
    body = (
        dump(selected)
        if format == "json"
        else "\n---\n\n".join(notes.markdown(item, lang) for item in selected)
    )
    return Response(
        body,
        media_type="application/json" if format == "json" else "text/markdown",
        headers={
            "Content-Disposition": f'attachment; filename="content-{keys[0][:8]}.{format}"'
        },
    )


app.mount("/static", StaticFiles(directory=ROOT / "static"))
app.mount("/media", StaticFiles(directory=queue.assets))
