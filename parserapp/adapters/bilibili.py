"""Public metadata, low resolution progressive MP4 and optional native captions."""

from urllib.parse import urlsplit

from .. import net
from .common import absolute, date

HEADERS = {"Referer": "https://www.bilibili.com/"}


def _api(path: str) -> dict:
    result = net.get("https://api.bilibili.com/x/" + path, headers=HEADERS).json()
    if result.get("code") != 0 or not result.get("data"):
        raise ValueError(
            f"B站 {path.split('?')[0]} 返回 {result.get('code')}，{result.get('message') or '未提供公开数据'}"
        )
    return result["data"]


def fetch(cid: str, url: str) -> dict:
    ident, _, p = cid.partition(":")
    arg = "bvid=" + ident if ident.lower().startswith("bv") else "aid=" + ident[2:]
    info = _api("web-interface/view?" + arg)
    pages = info.get("pages") or [info]
    if int(p or 1) > len(pages):
        raise ValueError("B站分集不存在")
    page = pages[int(p or 1) - 1]
    query = arg + "&cid=" + str(page["cid"])
    warnings, transcript, chapters = [], [], []
    try:
        details = _api("player/v2?" + query)
        chapters = [
            {"title": c.get("content", ""), "start": c.get("from", 0)}
            for c in details.get("view_points") or []
        ]
        subs = (details.get("subtitle") or {}).get("subtitles") or []
        tracks = sorted(subs, key=lambda row: "zh" not in row.get("lan", ""))
        if tracks and (track := absolute(tracks[0].get("subtitle_url"))):
            data = net.get(track, headers=HEADERS, media=True).json()
            transcript = [
                dict(start=s["from"], end=s["to"], text=s["content"])
                for s in data["body"]
            ]
    except (ValueError, KeyError, TypeError, OSError):
        warnings.append("B站公开字幕接口不可用，将尝试本地转写")
    video = ""
    try:
        player = _api("player/playurl?" + query + "&qn=16&fnval=1")
        parts = player.get("durl") or []
        if len(parts) != 1:
            raise ValueError("B站没有公开的单文件视频地址")
        urls = [parts[0].get("url"), *(parts[0].get("backup_url") or [])]
        # Prefer standard HTTPS distribution over P2P endpoints on arbitrary ports.
        candidates = [
            u
            for u in urls
            if absolute(u)
            and urlsplit(u).port in (None, 443)
            and (urlsplit(u).hostname or "").endswith(
                (".bilivideo.com", ".bilivideo.cn", ".bilivideo.net")
            )
        ]
        if not candidates:
            raise ValueError("B站未提供许可域名下的标准端口视频地址")
        video = candidates[-1]
    except (ValueError, KeyError, OSError) as exc:
        if not transcript:
            raise
        warnings.append(str(exc))
    return dict(
        title=info["title"] + (" · " + page["part"] if len(pages) > 1 else ""),
        author=info["owner"]["name"],
        published=date(info.get("pubdate")),
        duration=page.get("duration", 0),
        stats=info.get("stat") or {},
        body=info.get("desc") or "",
        cover=absolute(info.get("pic")),
        chapters=chapters,
        transcript=transcript,
        headers=HEADERS,
        video_url=video,
        warnings=warnings,
        raw={
            k: info.get(k)
            for k in (
                "bvid",
                "aid",
                "title",
                "pubdate",
                "duration",
                "stat",
                "desc",
                "pages",
                "owner",
            )
        },
    )
