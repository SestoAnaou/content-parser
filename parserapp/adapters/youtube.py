"""Public captions first, then small direct streams for local transcription."""

import re
from functools import lru_cache
from html import unescape
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

from .. import net
from .common import absolute, embedded
from .errors import CHALLENGE, UNAVAILABLE, AccessError, Restricted, challenge, classify


@lru_cache(maxsize=1)
def backend():
    try:
        from . import youtube_backend
    except ImportError:
        return None
    return youtube_backend


def _parse_captions(response):
    if response.text.lstrip().startswith("{"):
        events = response.json()["events"]
        rows = [
            dict(
                start=e["tStartMs"] / 1000,
                end=(e["tStartMs"] + e.get("dDurationMs", 0)) / 1000,
                text="".join(x.get("utf8", "") for x in e["segs"]).strip(),
            )
            for e in events
            if e.get("segs")
        ]
        return [row for row in rows if row["text"]]
    tree = ElementTree.fromstring(response.content)
    rows = []
    for tag in tree.iter():
        if tag.tag not in ("text", "p"):
            continue
        text = unescape("".join(tag.itertext())).strip()
        if not text:
            continue
        start = (
            float(tag.get("start", 0))
            if tag.tag == "text"
            else float(tag.get("t", 0)) / 1000
        )
        duration = (
            float(tag.get("dur", 0))
            if tag.tag == "text"
            else float(tag.get("d", 0)) / 1000
        )
        rows.append(dict(start=start, end=start + duration, text=text))
    return rows


def _tracks(player, info):
    tracks = []
    for track in (
        (player.get("captions") or {})
        .get("playerCaptionsTracklistRenderer", {})
        .get("captionTracks", [])
    ):
        tracks.append(
            (
                track.get("kind") == "asr",
                track.get("languageCode", ""),
                track.get("baseUrl"),
            )
        )
    for key in ("subtitles", "automatic_captions"):
        for lang, formats in (info.get(key) or {}).items():
            if lang == "live_chat":
                continue
            for fmt in sorted(formats, key=lambda f: f.get("ext") != "json3"):
                url = fmt.get("url")
                if (
                    fmt.get("ext") in ("json3", "srv1", "srv2", "srv3", None)
                    and url
                    and "tlang" not in parse_qs(urlsplit(url).query)
                ):
                    tracks.append((key == "automatic_captions", lang, url))
                    break
    # Manual tracks always win, even over Chinese automatic captions.
    return sorted(tracks, key=lambda t: (t[0], not t[1].startswith("zh")))


def _captions(player, info):
    failure = None
    tried = set()
    tracks = _tracks(player, info)
    for auto in (False, True):
        count = 0
        for automatic, _, url in tracks:
            if automatic != auto or not absolute(url) or url in tried or count >= 3:
                continue
            tried.add(url)
            count += 1
            try:
                rows = _parse_captions(net.get(url, media=True))
                if rows:
                    return rows, None
            except (
                ValueError,
                KeyError,
                TypeError,
                ElementTree.ParseError,
                OSError,
            ) as exc:
                failure = classify("youtube", exc)
    return [], failure


def _streams(player, info):
    streams = player.get("streamingData") or {}
    video, audio = [], []
    for fmt in [
        *(info.get("formats") or []),
        *(streams.get("formats") or []),
        *(streams.get("adaptiveFormats") or []),
    ]:
        url = absolute(fmt.get("url"))
        if (
            not url
            or fmt.get("has_drm")
            or fmt.get("drmFamilies")
            or fmt.get("fragments")
            or fmt.get("protocol") not in (None, "http", "https")
            or fmt.get("signatureCipher")
            or fmt.get("cipher")
        ):
            continue
        mime = fmt.get("mimeType", "")
        size = float(
            fmt.get("filesize")
            or fmt.get("contentLength")
            or fmt.get("filesize_approx")
            or 0
        )
        rate = fmt.get("abr") or fmt.get("tbr") or (fmt.get("bitrate") or 0) / 1000
        if not size:
            duration = info.get("duration") or (player.get("videoDetails") or {}).get(
                "lengthSeconds"
            )
            size = (float(duration or 1) * rate * 125) or float("inf")
        if mime.startswith("audio/") or fmt.get("vcodec") == "none":
            if fmt.get("acodec") != "none":
                audio.append((size, url))
        elif (
            mime.startswith("video/")
            or fmt.get("height")
            or fmt.get("vcodec")
            or fmt in streams.get("formats", [])
        ):
            video.append((fmt.get("height") or 9999, size, url))
    return min(video)[-1] if video else "", min(audio)[-1] if audio else ""


def _player(page, cid):
    try:
        data = embedded(page.text, r"ytInitialPlayerResponse")
    except ValueError:
        if challenge(page.text) or "/sorry/" in page.url:
            raise AccessError("youtube", CHALLENGE) from None
        return {}
    play = data.get("playabilityStatus") or {}
    if play.get("status") not in (None, "OK"):
        reason = str(play.get("reason") or "")
        if challenge(reason) or "playerCaptchaViewModel" in (
            play.get("errorScreen") or {}
        ):
            raise AccessError("youtube", CHALLENGE, "YouTube 要求进行人机验证")
        if play.get("status") == "LOGIN_REQUIRED" and not any(
            token in reason.lower()
            for token in ("private", "age", "会员", "年龄", "私享")
        ):
            raise AccessError("youtube", CHALLENGE, "平台要求登录")
        raise AccessError("youtube", UNAVAILABLE, "视频未开放播放")
    if (data.get("videoDetails") or {}).get("videoId") not in (None, cid):
        raise AccessError("youtube", UNAVAILABLE)
    return data


def fetch(cid: str, url: str) -> dict:
    try:
        page = net.get(url)
        player = _player(page, cid)
        return _item(cid, url, page, player)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise classify("youtube", exc) from None


def _item(cid, url, page, player):
    details = player.get("videoDetails") or {}
    info, warnings, failure = {}, [], None
    if engine := backend():
        try:
            info = engine.extract(cid, url, page)
        except AccessError as exc:
            if exc.layer == CHALLENGE or not details or isinstance(exc, Restricted):
                raise
            failure = exc
    if not info and details.get("videoId") != cid:
        raise AccessError("youtube", UNAVAILABLE)
    transcript, caption_failure = _captions(player, info)
    video, audio = _streams(player, info)
    if not transcript and not audio and not video:
        raise (
            caption_failure
            or failure
            or AccessError(
                "youtube",
                UNAVAILABLE,
                "没有可直接读取的公开字幕或媒体，请使用有权处理的本地文件",
            )
        )
    if caption_failure:
        warnings.append("YouTube 公开字幕不可读，尝试本地转写")
    if not video:
        warnings.append("YouTube 没有公开直连视频，无法提取关键帧")
    body = info.get("description") or details.get("shortDescription") or ""
    chapters = [
        dict(start=part["start_time"], title=part["title"])
        for part in info.get("chapters") or []
        if part.get("title") and "start_time" in part
    ]
    if not chapters:
        for h, m, s, title in re.findall(
            r"^(?:(\d+):)?(\d{1,2}):(\d{2})[ \t-]+(.+)$", body, re.MULTILINE
        ):
            chapters.append(
                dict(start=int(h or 0) * 3600 + int(m) * 60 + int(s), title=title)
            )
    thumbs = (details.get("thumbnail") or {}).get("thumbnails") or [{}]
    micro = (player.get("microformat") or {}).get("playerMicroformatRenderer", {})
    title = info.get("title") or details.get("title")
    if not title:
        raise AccessError("youtube", UNAVAILABLE)
    return dict(
        title=title,
        author=info.get("uploader") or details.get("author", ""),
        body=body,
        chapters=chapters,
        published=micro.get("publishDate") or info.get("upload_date") or "",
        duration=int(info.get("duration") or details.get("lengthSeconds") or 0),
        stats={"views": info.get("view_count", details.get("viewCount"))},
        cover=absolute(info.get("thumbnail") or thumbs[-1].get("url")),
        video_url=video,
        audio_url=audio if not transcript or video else "",
        headers={"Referer": "https://www.youtube.com/"},
        transcript=transcript,
        warnings=warnings,
        raw={
            "videoId": cid,
            "title": title,
            "channelId": info.get("channel_id") or details.get("channelId"),
        },
    )
