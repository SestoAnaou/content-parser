"""Keep platform diagnostics useful without exposing response bodies or signed URLs."""

import re

from .. import net

NETWORK = "网络层"
CHALLENGE = "平台风控层"
UNAVAILABLE = "内容不可用层"
NAMES = {"youtube": "YouTube", "x": "X", "xhs": "小红书"}
HINTS = {
    NETWORK: "请检查 DNS、代理和网络连接",
    CHALLENGE: "平台要求验证、登录或限制了请求，请稍后再试",
    UNAVAILABLE: "请确认内容公开、链接有效且在当前地区可用",
}


class AccessError(ValueError):
    def __init__(self, platform, layer, detail=""):
        self.layer = layer
        reason = detail or HINTS[layer]
        if detail.startswith("HTTP ") or detail.endswith("Error"):
            reason += " · " + HINTS[layer]
        super().__init__(f"{NAMES[platform]} · {layer} · {reason}")


class Restricted(AccessError):
    """An explicit access restriction must stop all extraction paths."""


def classify(platform, exc):
    if isinstance(exc, AccessError):
        return exc
    if isinstance(exc, net.RequestError):
        code = exc.status
        layer = (
            CHALLENGE
            if code in (401, 403, 429)
            else UNAVAILABLE
            if code and 400 <= code < 500 and code != 408
            else NETWORK
        )
        return AccessError(platform, layer, f"HTTP {code}" if code else str(exc))
    if isinstance(exc, OSError):
        return AccessError(platform, NETWORK, type(exc).__name__)
    return AccessError(platform, UNAVAILABLE)


def challenge(text):
    return bool(
        re.search(
            r"not a bot|confirm you.re human|captcha|unusual traffic|rate.limit|too many requests|"
            r"sign in to confirm|登录后查看|请先登录|安全验证|访问频繁|人机验证|滑块验证",
            text,
            re.IGNORECASE,
        )
    )
