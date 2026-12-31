"""Read-only, DNS-pinned HTTP transport. Every hop is checked independently."""

import ipaddress
import json
import re
import socket
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urljoin, quote

import certifi
import urllib3

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
RATE = 12 * 1024**2
MEDIA_HOSTS = """douyinvod.com douyinpic.com douyincdn.com douyin.com byteimg.com
bytedance.com bytecdn.cn ibytedtos.com toutiaoimg.com pstatp.com snssdk.com
amemv.com ixigua.com bytegecko.com bytegoofy.com bdimg.com bytescm.com
bilivideo.cn bilivideo.com bilibili.com hdslb.com bilivideo.net
googlevideo.com ytimg.com youtube.com ggpht.com googleusercontent.com
twimg.com xhscdn.com xiaohongshu.com xhslink.com xhs.cn""".split()


@dataclass
class Response:
    url: str
    content: bytes
    charset: str = "utf-8"

    @property
    def text(self) -> str:
        try:
            return self.content.decode(self.charset, "replace")
        except LookupError:
            return self.content.decode("utf8", "replace")

    def json(self):
        return json.loads(self.text)


def target(url: str, media: bool | str = False):
    if len(url) > 16384 or re.search(r"[\x00-\x20\\\x7f]", url):
        raise ValueError("链接包含非法字符或过长")
    u = urlsplit(url)
    if u.scheme not in ("https", "http") or not u.hostname or u.username is not None:
        raise ValueError("只支持公开的 HTTP 或 HTTPS 链接")
    port = 443 if u.scheme == "https" else 80
    if u.port is not None and u.port != port:
        raise ValueError("拒绝非标准端口")
    host = u.hostname.encode("idna").decode().lower().rstrip(".")
    if "%" in host or not re.fullmatch(r"[a-z0-9.:-]+", host):
        raise ValueError("域名无效")
    if isinstance(media, str) and host != media:
        raise ValueError("拒绝站外文章配图")
    if media is True and not any(
        host == d or host.endswith("." + d) for d in MEDIA_HOSTS
    ):
        raise ValueError(f"媒体域名不在许可列表 {host}")
    ips = [
        ipaddress.ip_address(a[4][0])
        for a in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ]
    for ip in ips:
        if (
            not ip.is_global
            or ip.is_multicast
            or ip.is_reserved
            or (
                ip.version == 6
                and (
                    ip.ipv4_mapped
                    or ip.sixtofour
                    or ip.teredo
                    or ip in ipaddress.ip_network("64:ff9b::/96")
                )
            )
        ):
            raise ValueError(f"{host} 解析到内网、回环或特殊地址，已拒绝访问")
    path = quote(u.path or "/", safe="/%:@!$&'()*+,;=-._~") + (
        "?" + quote(u.query, safe="/%?:@!$&'()*+,;=[]-._~") if u.query else ""
    )
    return host, port, str(ips[0]), path


def _read(
    url,
    headers=None,
    limit=8 * 1024**2,
    media=False,
    path=None,
    check=None,
    probe=False,
    api=None,
):
    start = time.monotonic()
    for _ in range(6):
        if check:
            check()
        host, port, ip, request_path = target(url, media)
        h = {"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "identity"}
        for key, value in (headers or {}).items():
            if key.lower() in {
                "user-agent",
                "accept",
                "referer",
                "origin",
                "accept-language",
                "range",
            }:
                h[key] = value
        if api:
            if port != 443:
                raise ValueError("模型服务必须使用 HTTPS")
            h.update(
                {
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + api[0],
                }
            )
        h["Host"] = f"[{host}]" if ":" in host else host
        pool = (
            urllib3.HTTPSConnectionPool(
                ip,
                port,
                server_hostname=host,
                assert_hostname=host,
                cert_reqs="CERT_REQUIRED",
                ca_certs=certifi.where(),
            )
            if port == 443
            else urllib3.HTTPConnectionPool(ip, port)
        )
        try:
            r = pool.urlopen(
                "POST" if api else "GET",
                request_path,
                body=api[1] if api else None,
                headers=h,
                redirect=False,
                retries=False,
                preload_content=False,
                timeout=urllib3.Timeout(connect=6, read=45 if api else 12),
            )
            try:
                if r.status in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                    if api:
                        raise ValueError("模型接口不可重定向")
                    url = urljoin(url, r.headers["Location"])
                    continue
                if not 200 <= r.status < 300:
                    raise ValueError(
                        f"{host} 返回 HTTP {r.status}，请确认内容公开可访问"
                    )
                if probe:
                    return Response(url, b"")
                if int(r.headers.get("Content-Length", 0)) > limit:
                    raise ValueError("下载超过大小上限")
                data = bytearray()
                size = 0
                out = Path(path).open("wb") if path else None
                try:
                    for chunk in r.stream(65536, decode_content=True):
                        if check:
                            check()
                        size += len(chunk)
                        if size > limit:
                            raise ValueError("下载超过大小上限")
                        if time.monotonic() - start > 180:
                            raise ValueError("下载超时")
                        if out:
                            out.write(chunk)
                        else:
                            data.extend(chunk)
                        delay = size / RATE - (time.monotonic() - start)
                        if delay > 0:
                            time.sleep(delay)
                finally:
                    if out:
                        out.close()
                charset = re.search(
                    r'charset=["\x27]?([\w.-]+)',
                    r.headers.get("Content-Type", ""),
                    re.I,
                )
                return Response(
                    url, bytes(data), charset.group(1) if charset else "utf-8"
                )
            finally:
                r.close()
        except urllib3.exceptions.HTTPError as e:
            raise ValueError(
                f"{host} 请求失败（{type(e).__name__}），请检查网络或平台访问限制"
            ) from None
        finally:
            pool.close()
    raise ValueError("重定向超过 5 次")


def get(url: str, *, headers=None, limit=8 * 1024**2, media=False) -> Response:
    return _read(url, headers, limit, media)


def resolve(url: str) -> str:
    return _read(url, probe=True).url


def download(
    url: str, path: Path, *, headers=None, limit=200 * 1024**2, check=None
) -> None:
    _read(url, headers, limit, True, path, check)


def complete(url: str, key: str, payload: dict):
    return _read(url, api=(key, json.dumps(payload).encode()), limit=2 * 1024**2).json()


def article_image(url: str, path: Path, origin: str, check):
    if not origin:
        raise ValueError("网页域名无效")
    _read(url, limit=8 * 1024**2, media=origin, path=path, check=check)
