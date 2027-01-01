"""Xiaohongshu public note state, excluding account and request state."""

from .. import net
from .common import MOBILE, absolute, date, embedded
from .errors import CHALLENGE, UNAVAILABLE, AccessError, challenge, classify


def fetch(cid: str, url: str) -> dict:
    try:
        return _fetch(cid, url)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise classify("xhs", exc) from None


def _fetch(cid, url):
    response = net.get(url, headers=MOBILE)
    if any(path in response.url for path in ("/login", "/captcha", "/verify")):
        raise AccessError("xhs", CHALLENGE)
    if "/404" in response.url:
        raise AccessError("xhs", UNAVAILABLE)
    try:
        state = embedded(response.text, r"window\.__INITIAL_STATE__")
    except ValueError:
        if challenge(response.text):
            raise AccessError("xhs", CHALLENGE) from None
        raise
    note = (state.get("note", {}).get("noteDetailMap", {}).get(cid) or {}).get("note")
    if not note:
        note = (state.get("noteData") or {}).get("data", {}).get("noteData")
    if not note or note.get("noteId", cid) != cid:
        if challenge(str(state.get("note", {}).get("errorMsg", ""))):
            raise AccessError("xhs", CHALLENGE)
        raise ValueError("小红书未返回匹配的公开笔记，可能需要登录或分享签名已过期")
    images = [
        absolute(i.get("urlDefault") or i.get("url") or i.get("urlPre"))
        for i in note.get("imageList") or []
    ]
    streams = ((note.get("video") or {}).get("media") or {}).get("stream") or {}
    variants = [
        v for codec in streams.values() for v in codec if absolute(v.get("masterUrl"))
    ]
    video = min(
        variants, key=lambda v: v.get("avgBitrate") or v.get("size") or 1e12, default={}
    )
    if note.get("type") == "video" and not video:
        raise ValueError("小红书公开页面未提供视频地址")
    return dict(
        title=note.get("title") or (note.get("desc") or "")[:80],
        author=(note.get("user") or {}).get("nickname") or "",
        published=date(note.get("time")),
        stats=note.get("interactInfo") or {},
        body=note.get("desc") or "",
        images=[] if video else list(filter(None, images)),
        cover=images[0] if images else "",
        video_url=video.get("masterUrl", ""),
        duration=(video.get("duration") or 0) / 1000,
        headers={"Referer": "https://www.xiaohongshu.com/"},
        raw={
            k: note.get(k)
            for k in (
                "noteId",
                "title",
                "desc",
                "type",
                "time",
                "interactInfo",
                "tagList",
            )
        },
    )
