"""Canonical share recognition and public content adapter registry."""

import hashlib
import re
from importlib import import_module
from urllib.parse import urlsplit, urlunsplit, parse_qs, unquote_plus

from .. import net
from .errors import NAMES, classify

DOMAINS = {
    "douyin": ("douyin.com", "iesdouyin.com"),
    "bilibili": ("bilibili.com", "b23.tv", "bili2233.cn"),
    "youtube": ("youtube.com", "youtu.be", "youtube-nocookie.com"),
    "x": ("twitter.com", "x.com", "t.co"),
    "xhs": ("xiaohongshu.com", "xhslink.com", "xhs.cn"),
}
SHORT = {
    "v.douyin.com",
    "b23.tv",
    "bili2233.cn",
    "t.co",
    "xhslink.com",
    "www.xhslink.com",
    "xhs.cn",
}


def identify(text: str, resolve: bool = True) -> tuple[str, str, str]:
    link = re.search(
        r"""https?://[^\s<>"'，。！？、；：‘’“”【】（）《》]+""", text, re.I
    )
    if not link:
        raise ValueError("请粘贴包含 http:// 或 https:// 的公开内容链接")
    url = link[0].rstrip(".,!;:)]}")
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    if (
        not host
        or parsed.username is not None
        or "\\" in url
        or parsed.port not in (None, 443 if parsed.scheme == "https" else 80)
    ):
        raise ValueError("链接的主机或端口无效")
    platform = next(
        (
            k
            for k, names in DOMAINS.items()
            if any(host == d or host.endswith("." + d) for d in names)
        ),
        "web",
    )
    if host in SHORT:
        if not resolve:
            return platform, "", url
        try:
            result = identify(net.resolve(url), False)
        except (ValueError, OSError) as exc:
            if platform in NAMES:
                raise classify(platform, exc) from None
            raise
        if not result[1] or (result[0] != platform and host != "t.co"):
            raise ValueError("短链未指向可识别的公开作品，请改用作品长链接")
        return result
    path, params = parsed.path, parse_qs(parsed.query)
    if platform == "douyin":
        m = re.search(r"/(video|note|slides)/(\d+)", path)
        cid = m[2] if m else params.get("modal_id", params.get("aweme_id", [""]))[0]
        if re.fullmatch(r"\d{5,24}", cid):
            kind = "note" if m and m[1] != "video" else "video"
            return platform, cid, f"https://www.douyin.com/{kind}/{cid}"
    elif platform == "bilibili":
        m = re.search(r"/(BV[0-9A-Za-z]{10}|av\d+)(?:/|$)", path, re.I)
        p = params.get("p", ["1"])[0]
        if m and p.isdigit() and 0 < int(p) < 10000:
            cid = m[1]
            page = str(int(p))
            return (
                platform,
                cid + (":" + page if page != "1" else ""),
                (
                    "https://www.bilibili.com/video/"
                    + cid
                    + ("?p=" + page if page != "1" else "")
                ),
            )
    elif platform == "youtube":
        m = re.search(r"/(?:shorts|embed|live)/([\w-]+)", path)
        cid = (
            path.strip("/").split("/")[0]
            if host.endswith("youtu.be")
            else (m[1] if m else params.get("v", [""])[0])
        )
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", cid):
            return platform, cid, "https://www.youtube.com/watch?v=" + cid
    elif platform == "x":
        m = re.search(r"/status(?:es)?/(\d+)", path)
        if m:
            return platform, m[1], "https://x.com/i/status/" + m[1]
    elif platform == "xhs":
        m = re.search(
            r"/(?:explore|discovery/item|search_result|user/profile/\w+)/([0-9a-fA-F]{24})",
            path,
        )
        if m:
            # A public share may require its own opaque signature. Preserve it for the request only.
            sig = "&".join(
                v
                for v in parsed.query.split("&")
                if v.partition("=")[0] in ("xsec_token", "xsec_source")
            )
            return (
                platform,
                m[1],
                "https://www.xiaohongshu.com/explore/"
                + m[1]
                + ("?" + sig if sig else ""),
            )
    else:
        query = "&".join(
            s
            for s in parsed.query.split("&")
            if not re.match(
                r"^(utm_.*|fbclid|gclid|spm)$", unquote_plus(s.partition("=")[0]), re.I
            )
        )
        url = urlunsplit(
            (
                parsed.scheme,
                f"[{host}]" if ":" in host else host,
                path or "/",
                query,
                "",
            )
        )
        return "web", hashlib.sha256(url.encode()).hexdigest(), url
    raise ValueError("未识别到作品 ID，请使用具体作品的公开链接")


def fetch(platform: str, content_id: str, url: str) -> dict:
    if platform not in (*DOMAINS, "web"):
        raise ValueError("暂不支持该平台")
    data = import_module("." + platform, __name__).fetch(content_id, url)
    return dict(
        dict(
            title="",
            author="",
            published="",
            duration=0,
            cover="",
            stats={},
            body="",
            transcript=[],
            images=[],
            chapters=[],
            raw={},
            video_url="",
            audio_url="",
            headers={},
        ),
        **data,
    )
