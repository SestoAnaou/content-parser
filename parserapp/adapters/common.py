"""Helpers for reading untrusted platform data. Never evaluate embedded script."""

import json
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

MOBILE = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Mobile/15E148 Safari/604.1"
}


def date(ts) -> str:
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(
            ts / 1000 if ts > 1e11 else ts, timezone.utc
        ).isoformat()
    return str(ts or "")


def absolute(value) -> str:
    if isinstance(value, str):
        if value.startswith("//"):
            value = "https:" + value
        if urlsplit(value).scheme in ("http", "https"):
            return value
    return ""


def embedded(text: str, marker: str) -> dict:
    match = re.search(marker + r"\s*=\s*", text)
    if not match:
        raise ValueError("没有公开的页面数据，可能需要登录、验证或页面结构已更新")
    raw = text[match.end() :]
    if "undefined" in raw:
        # Some sites serialize JS undefined instead of JSON null. Leave strings unchanged.
        raw = re.sub(
            r'"(?:[^"\\]|\\.)*"|\bundefined\b',
            lambda m: "null" if m[0] == "undefined" else m[0],
            raw,
        )
    return json.JSONDecoder().raw_decode(raw)[0]
