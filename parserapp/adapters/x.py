"""Read a public embedded tweet, including long-form text when provided."""

from urllib.parse import quote

from bs4 import BeautifulSoup

from .. import net
from .common import absolute
from .errors import CHALLENGE, AccessError, challenge, classify


def _read(url):
    response = net.get(url)
    try:
        data = response.json()
    except ValueError:
        if challenge(response.text) or "/login" in response.url:
            raise AccessError("x", CHALLENGE) from None
        raise
    if not isinstance(data, dict):
        raise ValueError("嵌入页面无正文")
    if challenge(str(data.get("errors") or data.get("error") or "")):
        raise AccessError("x", CHALLENGE)
    return data


def fetch(cid: str, url: str) -> dict:
    try:
        return _fetch(cid, url)
    except (KeyError, TypeError, AttributeError, ValueError, OSError) as exc:
        raise classify("x", exc) from None


def _fetch(cid: str, url: str) -> dict:
    try:
        row = _read(
            f"https://cdn.syndication.twimg.com/tweet-result?id={cid}&lang=en&token=a"
        )
        if str(row.get("id_str")) != cid or not row.get("text"):
            raise ValueError("嵌入页面没有对应帖子")
    except (ValueError, OSError) as e:
        first = classify("x", e)
        if first.layer == CHALLENGE:
            raise first from None
        try:
            embed = _read(
                "https://publish.twitter.com/oembed?omit_script=true&url="
                + quote(url, safe="")
            )
            p = BeautifulSoup(embed["html"], "lxml").select_one("blockquote p")
            if not p or not p.get_text(strip=True):
                raise ValueError("嵌入页面无正文")
            body = p.get_text(" ", strip=True)
            return dict(
                title=body[:80],
                body=body,
                author=embed.get("author_name", ""),
                raw={"id": cid, "text": body},
                warnings=["仅获取到 X 公开嵌入文本，媒体和长文可能不完整"],
            )
        except (ValueError, OSError, KeyError) as fallback:
            raise classify("x", fallback) from None
    body = (row.get("note_tweet") or {}).get("text") or row["text"]
    photos = [absolute(i.get("url")) for i in row.get("photos") or []]
    variants = [
        v
        for v in (row.get("video") or {}).get("variants", [])
        if v.get("type", v.get("content_type")) == "video/mp4"
        and absolute(v.get("src") or v.get("url"))
    ]
    video = min(variants, key=lambda v: v.get("bitrate") or 1e12, default={})
    return dict(
        title=body[:80],
        body=body,
        author=(row.get("user") or {}).get("name", ""),
        published=row.get("created_at") or "",
        images=list(filter(None, photos)),
        stats={k: v for k, v in row.items() if k.endswith("_count")},
        video_url=video.get("src") or video.get("url", ""),
        raw={
            k: row.get(k)
            for k in ("id_str", "text", "note_tweet", "created_at", "favorite_count")
        },
    )
