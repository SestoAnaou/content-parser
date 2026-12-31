"""Read a public embedded tweet, including long-form text when provided."""

from urllib.parse import quote
from bs4 import BeautifulSoup

from .. import net
from .common import absolute


def fetch(cid: str, url: str) -> dict:
    try:
        row = net.get(
            f"https://cdn.syndication.twimg.com/tweet-result?id={cid}&lang=en&token=a"
        ).json()
        if str(row.get("id_str")) != cid or not row.get("text"):
            raise ValueError("嵌入页面没有对应帖子")
    except (ValueError, OSError) as e:
        try:
            embed = net.get(
                "https://publish.twitter.com/oembed?omit_script=true&url="
                + quote(url, safe="")
            ).json()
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
            raise ValueError(f"X 公开嵌入接口不可用。{e}。{fallback}") from None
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
        author=row["user"]["name"],
        published=row.get("created_at") or "",
        images=list(filter(None, photos)),
        stats={k: v for k, v in row.items() if k.endswith("_count")},
        video_url=video.get("src") or video.get("url", ""),
        raw={
            k: row.get(k)
            for k in ("id_str", "text", "note_tweet", "created_at", "favorite_count")
        },
    )
