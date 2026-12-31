"""Public watch-page data only. No deciphering, login or access-challenge handling."""

import re
from html import unescape
from xml.etree import ElementTree

from .. import net
from .common import absolute, embedded


def _captions(data: dict) -> list:
    tracks = (
        data.get("captions", {})
        .get("playerCaptionsTracklistRenderer", {})
        .get("captionTracks", [])
    )
    if not tracks:
        return []
    track = min(
        tracks,
        key=lambda t: (
            not t.get("languageCode", "").startswith("zh"),
            t.get("kind") == "asr",
        ),
    )
    response = net.get(track["baseUrl"], media=True)
    if response.text.lstrip().startswith("{"):
        events = response.json()["events"]
        return [
            dict(
                start=e["tStartMs"] / 1000,
                end=(e["tStartMs"] + e.get("dDurationMs", 0)) / 1000,
                text="".join(x.get("utf8", "") for x in e["segs"]).strip(),
            )
            for e in events
            if e.get("segs")
        ]
    tree = ElementTree.fromstring(response.content)
    rows = []
    for tag in tree.iter():
        if tag.tag in ("text", "p"):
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
            rows.append(
                dict(
                    start=start,
                    end=start + duration,
                    text=unescape("".join(tag.itertext())).strip(),
                )
            )
    return rows


def fetch(cid: str, url: str) -> dict:
    data = embedded(net.get(url).text, r"ytInitialPlayerResponse")
    play = data.get("playabilityStatus") or {}
    info = data.get("videoDetails") or {}
    if play.get("status") != "OK" or info.get("videoId") != cid:
        raise ValueError(
            "YouTube 未提供公开播放信息。"
            + str(play.get("reason") or "请检查公开范围及网络")
        )
    warnings = []
    try:
        transcript = _captions(data)
    except (ValueError, KeyError, TypeError, ElementTree.ParseError, OSError):
        transcript = []
        warnings.append("YouTube 公开字幕不可读，尝试本地转写")
    streams = data.get("streamingData") or {}
    formats = [v for v in streams.get("formats", []) if absolute(v.get("url"))]
    video = min(formats, key=lambda v: v.get("height") or 9999, default={}).get(
        "url", ""
    )
    if not video:
        if not transcript:
            raise ValueError(
                "YouTube 没有可直接读取的公开字幕或视频地址，请上传有权使用的本地文件"
            )
        warnings.append("YouTube 没有公开直连视频，仅保存元数据和字幕")
    body = info.get("shortDescription") or ""
    chapters = []
    for h, m, s, title in re.findall(
        r"^(?:(\d+):)?(\d{1,2}):(\d{2})[ \t-]+(.+)$", body, re.M
    ):
        chapters.append(
            dict(start=int(h or 0) * 3600 + int(m) * 60 + int(s), title=title)
        )
    thumbs = info.get("thumbnail", {}).get("thumbnails") or [{}]
    micro = data.get("microformat", {}).get("playerMicroformatRenderer", {})
    return dict(
        title=info["title"],
        author=info.get("author", ""),
        body=body,
        chapters=chapters,
        published=micro.get("publishDate", ""),
        duration=int(info.get("lengthSeconds") or 0),
        stats={"views": info.get("viewCount")},
        cover=absolute(thumbs[-1].get("url")),
        video_url=video,
        transcript=transcript,
        warnings=warnings,
        raw=info,
    )
