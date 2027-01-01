"""All adapters use bounded mock responses. No external network is required."""

import json

import pytest
from parserapp import net
from parserapp.adapters import identify, fetch


def response(obj):
    if not isinstance(obj, str):
        obj = json.dumps(obj)
    return net.Response("https://example.org/", obj.encode())


@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "复制 https://www.douyin.com/note/1234567?utm_medium=a 到抖音。",
            ("douyin", "1234567"),
        ),
        (
            "视频 https://www.bilibili.com/video/BV1Ep2kznEVf/?p=2&spm=foo",
            ("bilibili", "BV1Ep2kznEVf:2"),
        ),
        ("https://youtu.be/jNQXAC9IVRw?t=18", ("youtube", "jNQXAC9IVRw")),
        ("https://www.youtube.com/shorts/jNQXAC9IVRw", ("youtube", "jNQXAC9IVRw")),
        ("https://twitter.com/jack/status/20?s=20", ("x", "20")),
        (
            "https://www.xiaohongshu.com/discovery/item/65ab03af000000002c00dd5c",
            ("xhs", "65ab03af000000002c00dd5c"),
        ),
    ],
)
def test_identify(text, expected):
    assert identify(text)[:2] == expected


def test_aliases(monkeypatch):
    monkeypatch.setattr(
        net, "resolve", lambda u: "https://www.douyin.com/video/1234567?foo=bar"
    )
    short = "快来看看 https://v.douyin.com/abc/。"
    assert identify(short, False)[1] == ""
    assert identify(short) == identify("https://www.douyin.com/video/1234567")
    assert identify("https://example.org?utm_source=x&a=%2F#top") == identify(
        "https://example.org/?a=%2F"
    )
    assert identify("https://douyin.com.attacker.example/video/1234567")[0] == "web"
    with pytest.raises(ValueError):
        identify("https://user:password@example.org/path")


def test_feed_matches_id_and_minimum_rate(monkeypatch):
    video = {
        "duration": 3000,
        "bit_rate": [
            {"bit_rate": x, "play_addr": {"url_list": [f"https://v.douyinvod.com/{x}"]}}
            for x in [900, 100, 750]
        ],
    }
    rows = [
        {"aweme_id": "111111", "desc": "推荐"},
        {"aweme_id": "123456", "video": video, "desc": "正确"},
    ]
    monkeypatch.setattr(net, "get", lambda *a, **kw: response({"aweme_list": rows}))
    item = fetch(*identify("https://www.douyin.com/video/123456"))
    assert (
        item["title"] == "正确"
        and item["video_url"].endswith("/100")
        and item["duration"] == 3
    )


def test_ssr_fallback(monkeypatch):
    pic = {"url_list": ["https://cdn.douyinpic.com/1"]}
    state = {
        "loaderData": {
            "note_(id)/page": {
                "videoInfoRes": {
                    "item_list": [
                        {"aweme_id": "123456", "images": [pic, pic], "desc": "两张图"}
                    ]
                }
            }
        }
    }
    values = iter(
        [
            {"aweme_list": []},
            "<script>window._ROUTER_DATA = " + json.dumps(state) + ";</script>",
        ]
    )
    monkeypatch.setattr(net, "get", lambda *a, **kw: response(next(values)))
    item = fetch(*identify("https://www.douyin.com/note/123456"))
    assert len(item["images"]) == 2 and not item["video_url"]


@pytest.mark.parametrize(
    "url,fixtures",
    [
        (
            "https://www.bilibili.com/video/BV1Ep2kznEVf",
            [
                {
                    "code": 0,
                    "data": {"title": "test", "owner": {"name": "tester"}, "cid": 4},
                },
                {
                    "code": 0,
                    "data": {
                        "subtitle": {
                            "subtitles": [{"subtitle_url": "//i.hdslb.com/cc.json"}]
                        }
                    },
                },
                {"body": [{"from": 0, "to": 1, "content": "一句话"}]},
                {
                    "code": 0,
                    "data": {"durl": [{"url": "https://cdn.bilivideo.com/1.mp4"}]},
                },
            ],
        ),
        (
            "https://x.com/jack/status/20",
            [{"id_str": "20", "text": "test", "user": {"name": "tester"}}],
        ),
        (
            "https://youtu.be/jNQXAC9IVRw",
            [
                "ytInitialPlayerResponse = "
                + json.dumps(
                    {
                        "playabilityStatus": {"status": "OK"},
                        "videoDetails": {"videoId": "jNQXAC9IVRw", "title": "test"},
                        "captions": {
                            "playerCaptionsTracklistRenderer": {
                                "captionTracks": [
                                    {"baseUrl": "https://www.youtube.com/test"}
                                ]
                            }
                        },
                    }
                ),
                '<transcript><text start="0" dur="1">hello</text></transcript>',
            ],
        ),
        (
            "https://www.xiaohongshu.com/explore/65ab03af000000002c00dd5c",
            [
                'window.__INITIAL_STATE__={"note":{"noteDetailMap":{"65ab03af000000002c00dd5c":{"note":{"title":"test","desc":"undefined","empty":undefined}}}}}'
            ],
        ),
        (
            "https://example.com",
            ["<title>test</title><article><p>text</p><script>skip</script></article>"],
        ),
    ],
)
def test_output(monkeypatch, url, fixtures):
    # Exercise the source-only watch-page fallback without optional dependencies.
    monkeypatch.setattr("parserapp.adapters.youtube.backend", lambda: None)
    values = iter(fixtures)
    monkeypatch.setattr(net, "get", lambda *a, **kw: response(next(values)))
    item = fetch(*identify(url))
    assert item["title"] == "test"
    assert isinstance(item["stats"], dict) and isinstance(item["raw"], dict)
    assert isinstance(item["body"], str) and "skip" not in item["body"]
    assert isinstance(item["images"], list) and isinstance(item["transcript"], list)
    if "youtu" in url or "bilibili" in url:
        assert item["transcript"][0]["end"] == 1
