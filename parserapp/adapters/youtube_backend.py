"""Only the public YouTube extractor. All I/O stays in our guarded transport."""

import io
from urllib.parse import parse_qs, urlsplit

from yt_dlp import YoutubeDL, version
from yt_dlp.extractor.youtube import YoutubeIE
from yt_dlp.globals import plugin_dirs
from yt_dlp.networking import Response
from yt_dlp.networking.exceptions import TransportError
from yt_dlp.utils import YoutubeDLError

from .. import net
from .errors import CHALLENGE, UNAVAILABLE, AccessError, Restricted, challenge, classify

# Disable discovery of user plugins before constructing the first extractor.
plugin_dirs.value = []
VERSION = version.__version__


class PublicYoutubeDL(YoutubeDL):
    def __init__(self, cid, page):
        self.cid = cid
        self.page = page
        self.failure = None
        self.remaining = 8
        super().__init__(
            {
                "quiet": True,
                "no_warnings": True,
                "skip_download": True,
                "cachedir": False,
                "noplaylist": True,
                "geo_bypass": False,
                "cookiefile": None,
                "cookiesfrombrowser": None,
                "usenetrc": False,
                "proxy": "",
                "js_runtimes": {},
                "remote_components": [],
                "extractor_retries": 0,
                "retries": 0,
                "extractor_args": {
                    "youtube": {
                        "player_skip": ["js"],
                        "skip": ["dash", "hls", "translated_subs"],
                    }
                },
            },
            auto_init=False,
        )

    def urlopen(self, req):
        parsed = urlsplit(req.url)
        try:
            if (
                req.method == "GET"
                and parsed.hostname == "www.youtube.com"
                and (
                    parsed.path == "/watch"
                    and parse_qs(parsed.query).get("v") == [self.cid]
                )
            ):
                result = self.page
            else:
                self.remaining -= 1
                if (
                    self.remaining < 0
                    or req.method not in ("GET", "POST")
                    or (
                        req.data is not None
                        and (
                            not isinstance(req.data, bytes)
                            or len(req.data) > 512 * 1024
                        )
                    )
                ):
                    raise ValueError("不支持的元数据请求")
                result = net.youtube_request(
                    req.url, headers=req.headers, payload=req.data
                )
        except (OSError, ValueError) as exc:
            self.failure = classify("youtube", exc)
            raise TransportError(str(self.failure)) from None
        return Response(io.BytesIO(result.content), result.url, result.headers or {})


def extract(cid, url, page):
    with PublicYoutubeDL(cid, page) as client:
        try:
            info = YoutubeIE(client).extract(url)
        except YoutubeDLError as exc:
            if challenge(str(exc)):
                raise AccessError("youtube", CHALLENGE) from None
            if any(
                term in str(exc).lower()
                for term in (
                    "private video",
                    "members-only",
                    "sign in",
                    "not available in your country",
                    "not made this video available",
                    "age-restricted",
                    "premium only",
                    "drm protected",
                )
            ):
                raise Restricted("youtube", UNAVAILABLE, "视频有访问限制") from None
            if client.failure:
                raise client.failure from None
            raise AccessError("youtube", UNAVAILABLE) from None
        if not info or info.get("id") != cid or info.get("_type", "video") != "video":
            raise AccessError("youtube", UNAVAILABLE)
        if info.get("availability") in (
            "private",
            "premium_only",
            "subscriber_only",
            "needs_auth",
        ):
            raise Restricted("youtube", UNAVAILABLE, "视频有访问限制")
        return info
