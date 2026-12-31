"""Read the mobile feed, then public server-rendered shares if needed."""

from .. import net
from .common import MOBILE, absolute, date, embedded


def _match(rows: list, cid: str) -> dict:
    return next((r for r in rows or [] if str(r.get("aweme_id")) == cid), {})


def _first(source: dict | None) -> str:
    urls = (source or {}).get("url_list") or []
    return next((absolute(u) for u in urls if absolute(u)), "")


def _ssr(kind: str, cid: str) -> dict:
    response = net.get(f"https://www.iesdouyin.com/share/{kind}/{cid}/", headers=MOBILE)
    obj = embedded(response.text, r"window\._ROUTER_DATA")
    for section in obj["loaderData"].values():
        if isinstance(section, dict):
            item = _match((section.get("videoInfoRes") or {}).get("item_list"), cid)
            if item:
                return item
    raise ValueError("公开页面没有匹配的作品 ID")


def fetch(cid: str, url: str) -> dict:
    errors = []
    row = {}
    source = "feed"
    try:
        response = net.get(
            f"https://aweme.snssdk.com/aweme/v1/feed/?aweme_id={cid}&aid=1128",
            headers=MOBILE,
        )
        row = _match(response.json().get("aweme_list"), cid)
    except (ValueError, KeyError, TypeError, OSError) as e:
        errors.append(f"Feed {e}")
    if not row or "/note/" in url or row.get("images"):
        for kind in (
            ["note", "video"]
            if "/note/" in url or row.get("images")
            else ["video", "note"]
        ):
            try:
                row = _ssr(kind, cid)
                source = "share/" + kind
                break
            except (ValueError, KeyError, TypeError, OSError) as e:
                errors.append(f"{kind} {e}")
    if not row:
        raise ValueError("抖音 Feed 未匹配作品，SSR 读取失败。" + "，".join(errors))
    video = row.get("video") or {}
    images = [_first(pic) for pic in row.get("images") or []]
    if not all(images):
        raise ValueError("抖音图文中的原图地址缺失，请重新解析")
    variants = sorted(
        video.get("bit_rate") or [], key=lambda v: v.get("bit_rate") or 1e12
    )
    media = next(
        (_first(v.get("play_addr")) for v in variants if _first(v.get("play_addr"))),
        _first(video.get("play_addr")),
    )
    if not images and not media:
        raise ValueError("抖音未提供公开媒体地址")
    desc = row.get("desc") or ""
    stats = row.get("statistics") or {}
    author = (row.get("author") or {}).get("nickname") or ""
    return dict(
        title=(row.get("item_title") or desc or f"{author}的抖音作品").splitlines()[0][
            :160
        ],
        author=author,
        body=desc,
        published=date(row.get("create_time")),
        stats={
            k: v
            for k, v in stats.items()
            if k.endswith("_count") and isinstance(v, int)
        },
        images=images,
        cover=images[0] if images else _first(video.get("cover")),
        duration=0 if images else (video.get("duration") or 0) / 1000,
        video_url="" if images else media,
        headers=MOBILE,
        chapters=[
            dict(
                title=c.get("desc") or c.get("title") or "",
                start=(c.get("timestamp") or 0) / 1000,
            )
            for c in row.get("chapter_list") or []
        ],
        raw={
            "source": source,
            "nickname": author,
            "video": {k: video.get(k) for k in ("duration", "width", "height")},
            "image_count": len(images),
            "rates": [v.get("bit_rate") for v in variants],
            **{
                k: row.get(k)
                for k in (
                    "aweme_id",
                    "aweme_type",
                    "desc",
                    "create_time",
                    "statistics",
                    "chapter_list",
                )
            },
        },
    )
