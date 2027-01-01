"""Synthetic public media. Do not contact any content platform in tests."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from parserapp import adapters, media, net
from parserapp.adapters import youtube
from parserapp.adapters.errors import AccessError

CID = "jNQXAC9IVRw"
URL = "https://www.youtube.com/watch?v=" + CID
BASE = "https://www.youtube.com/"
CDN = "https://video.googlevideo.com/"


def watch(**data):
    player = {
        "playabilityStatus": {"status": "OK"},
        "videoDetails": {"title": "sample", "videoId": CID, "lengthSeconds": "10"},
        **data,
    }
    body = "<script>var ytInitialPlayerResponse = " + json.dumps(player) + ";</script>"
    return net.Response(URL, body.encode())


def backend(monkeypatch, **data):
    stub = Mock(return_value={"id": CID, "title": "public", **data})
    monkeypatch.setattr(youtube, "backend", lambda: SimpleNamespace(extract=stub))
    return stub


def test_bundled_extractor_uses_guarded_transport(monkeypatch):
    pytest.importorskip("yt_dlp")
    engine = youtube.backend()
    assert engine
    page = watch(
        streamingData={
            "formats": [
                {
                    "url": CDN + "clip",
                    "itag": 18,
                    "mimeType": "video/mp4",
                    "height": 360,
                }
            ]
        }
    )

    def metadata(url, **kwargs):
        assert url.startswith(BASE + "youtubei/v1/")
        return net.Response(url, b"{}")

    monkeypatch.setattr(net, "youtube_request", metadata)
    monkeypatch.setattr(
        net.socket, "getaddrinfo", lambda *a, **kw: pytest.fail("unexpected DNS")
    )
    with engine.PublicYoutubeDL(CID, page) as client:
        assert not any(
            client.params[k]
            for k in (
                "cookiefile",
                "cookiesfrombrowser",
                "geo_bypass",
                "js_runtimes",
                "remote_components",
                "cachedir",
            )
        )
    info = engine.extract(CID, URL, page)
    assert info["id"] == CID and info["title"] == "sample"


def test_manual_before_automatic_across_sources(monkeypatch):
    backend(monkeypatch, subtitles={"en": [{"url": BASE + "english", "ext": "json3"}]})
    initial = watch(
        captions={
            "playerCaptionsTracklistRenderer": {
                "captionTracks": [
                    {"languageCode": "zh", "kind": "asr", "baseUrl": BASE + "auto"}
                ]
            }
        }
    )

    def get(url, **kwargs):
        if url == URL:
            return initial
        assert url == BASE + "english" and kwargs["media"]
        return net.Response(
            url,
            b'{"events":[{"tStartMs":200,"dDurationMs":1100,"segs":[{"utf8":"hello"}]}]}',
        )

    monkeypatch.setattr(net, "get", get)
    item = youtube.fetch(CID, URL)
    assert item["transcript"] == [{"start": 0.2, "end": 1.3, "text": "hello"}]
    assert item["title"] == "public" and not item["audio_url"]


def test_unreadable_manual_falls_back_to_auto(monkeypatch):
    backend(
        monkeypatch,
        subtitles={"zh": [{"url": BASE + "manual"}]},
        automatic_captions={"en": [{"url": BASE + "auto"}]},
    )

    def get(url, **kw):
        if url == URL:
            return watch()
        if url.endswith("manual"):
            raise net.RequestError("forbidden", 403)
        return net.Response(
            url, b'<timedtext><p t="2000" d="1500"><s>speech</s></p></timedtext>'
        )

    monkeypatch.setattr(net, "get", get)
    assert youtube.fetch(CID, URL)["transcript"] == [
        {"start": 2, "end": 3.5, "text": "speech"}
    ]


def test_no_subtitles_uses_smallest_audio_and_extracts_frames(monkeypatch, tmp_path):
    backend(
        monkeypatch,
        formats=[
            {"vcodec": "none", "abr": 120, "url": CDN + "large"},
            {"vcodec": "none", "abr": 48, "url": CDN + "small"},
            {"vcodec": "none", "abr": 20, "url": CDN + "drm", "has_drm": True},
            {"height": 360, "url": CDN + "large-video"},
            {"height": 120, "url": CDN + "video", "vcodec": "h264", "acodec": "none"},
            {"height": 90, "url": CDN + "manifest", "protocol": "m3u8_native"},
            {"height": 50, "url": CDN + "restricted", "signatureCipher": "unavailable"},
        ],
    )
    monkeypatch.setattr(net, "get", lambda *_: watch())
    item = adapters.fetch("youtube", CID, URL)
    item["platform"] = "youtube"
    downloads = []

    def download(url, path, **kw):
        downloads.append(url)
        path.write_bytes(url.encode())

    def ffmpeg(src, args, check):
        assert src.read_bytes() == (CDN + "small").encode()
        from pathlib import Path

        Path(args[-1]).write_bytes(b"pcm")

    monkeypatch.setattr(net, "download", download)
    monkeypatch.setattr(
        media,
        "_inspect",
        lambda f, c: (5.0, f.name == "video.mp4", f.name == "audio.m4a"),
    )
    monkeypatch.setattr(media, "asr_ready", lambda: True)
    monkeypatch.setattr(media, "_ffmpeg", ffmpeg)
    monkeypatch.setattr(media, "_recognize", lambda *_: [{"text": "speech"}])
    monkeypatch.setattr(media, "_frames", lambda *_: [{"path": "frame.jpg"}])
    media.process(item, tmp_path, False, lambda _: None, lambda: None)
    assert downloads == [CDN + "video", CDN + "small"]
    assert item["transcript_source"] == "本地转写" and item["assets"]["frames"]
    assert not list(tmp_path.iterdir()) and "googlevideo" not in str(item["raw"])


def test_video_error_keeps_valid_captions(monkeypatch, tmp_path):
    def denied(*a, **kw):
        raise net.RequestError("forbidden", 403)

    monkeypatch.setattr(net, "download", denied)
    item = {
        "video_url": CDN + "video",
        "platform": "youtube",
        "transcript": [{"text": "speech"}],
    }
    media.process(item, tmp_path, False, lambda _: None, lambda: None)
    assert item["transcript_source"] == "字幕" and "平台风控层" in item["warnings"][0]


@pytest.mark.parametrize(
    "status,reason,layer",
    [
        ("LOGIN_REQUIRED", "Sign in to confirm you’re not a bot", "平台风控层"),
        ("LOGIN_REQUIRED", "This video is private", "内容不可用层"),
        ("UNPLAYABLE", "Not available in your country", "内容不可用层"),
        ("ERROR", "removed", "内容不可用层"),
    ],
)
def test_no_retry_on_access_restrictions(monkeypatch, status, reason, layer):
    stub = backend(monkeypatch)
    monkeypatch.setattr(
        net,
        "get",
        lambda *_: watch(playabilityStatus={"status": status, "reason": reason}),
    )
    with pytest.raises(AccessError, match=layer):
        youtube.fetch(CID, URL)
    stub.assert_not_called()


@pytest.mark.parametrize("platform", ["youtube", "x", "xhs"])
@pytest.mark.parametrize(
    "exc,layer",
    [
        (net.RequestError("timeout"), "网络层"),
        (OSError("DNS"), "网络层"),
        (net.RequestError("403", 403), "平台风控层"),
        (net.RequestError("429", 429), "平台风控层"),
        (net.RequestError("404", 404), "内容不可用层"),
    ],
)
def test_access_layers(monkeypatch, platform, exc, layer):
    monkeypatch.setattr(net, "get", Mock(side_effect=exc))
    with pytest.raises(AccessError, match=layer):
        adapters.fetch(platform, CID, URL)


@pytest.mark.parametrize(
    "platform,body",
    [("xhs", b"captcha"), ("x", b"unusual traffic"), ("youtube", b"not a bot")],
)
def test_challenge_html(monkeypatch, platform, body):
    monkeypatch.setattr(net, "get", lambda *a, **kw: net.Response(URL, body))
    with pytest.raises(AccessError, match="平台风控层"):
        adapters.fetch(platform, CID, URL)
