"""Bounded HTTP transport. Revalidate every hop and TUN connection."""

import ipaddress
import json
import logging
import re
import socket
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from urllib.parse import quote, urljoin, urlsplit

import certifi
import urllib3

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
RATE = 12 * 1024**2
FAKE_IP = ipaddress.ip_network("198.18.0.0/15")
fake_ip_seen = Event()
system_proxy_seen = Event()
log = logging.getLogger(__name__)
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
    headers: dict | None = None

    @property
    def text(self) -> str:
        try:
            return self.content.decode(self.charset, "replace")
        except LookupError:
            return self.content.decode("utf8", "replace")

    def json(self):
        return json.loads(self.text)


class RequestError(ValueError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def _addresses(host, port):
    ips = [
        ipaddress.ip_address(a[4][0])
        for a in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ]
    if not ips:
        raise RequestError("DNS 没有返回可用地址")
    return ips


def _check_public(host, ip):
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
        raise RequestError(f"{host} 解析到内网、回环或特殊地址，已拒绝访问")


def _fake_domain(host, ips):
    # Legacy IPv4 forms (integer, octal, hex, abbreviated) are literals too.
    return (
        ":" not in host
        and host != "localhost"
        and not host.endswith(".localhost")
        and not re.fullmatch(
            r"(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+))*", host
        )
        and all(ip in FAKE_IP for ip in ips)
    )


class _TunnelConnection:
    def _new_conn(self):
        # Resolve the domain at connect time, without an unchecked third DNS
        # lookup between validation and connect. Never change global DNS hooks.
        ips = _addresses(self.host, self.port)
        if not _fake_domain(self.host, ips):
            raise RequestError("连接时 DNS 地址已变化，已拒绝访问")
        fake_ip_seen.set()
        log.info("TUN fake-IP connection for %s", self.host)
        for ip in ips:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                for option in self.socket_options or ():
                    sock.setsockopt(*option)
                sock.settimeout(self.timeout)
                if self.source_address:
                    sock.bind(self.source_address)
                sock.connect((str(ip), self.port))
                return sock
            except OSError as exc:
                sock.close()
                error = exc
        raise urllib3.exceptions.NewConnectionError(self, "TUN 连接失败") from error


class _TunnelHTTP(_TunnelConnection, urllib3.connection.HTTPConnection):
    pass


class _TunnelHTTPS(_TunnelConnection, urllib3.connection.HTTPSConnection):
    pass


class _TunnelHTTPPool(urllib3.HTTPConnectionPool):
    ConnectionCls = _TunnelHTTP


class _TunnelHTTPSPool(urllib3.HTTPSConnectionPool):
    ConnectionCls = _TunnelHTTPS


def _system_proxy(host):
    """Use only the OS-configured local HTTPS tunnel for known platform hosts."""
    read = getattr(urllib.request, "getproxies_macosx_sysconf", None)
    if not read or not any(
        host == d or host.endswith("." + d)
        for d in (
            "youtube.com",
            "youtubei.googleapis.com",
            "googlevideo.com",
            "ytimg.com",
            "twimg.com",
            "twitter.com",
            "x.com",
            "t.co",
        )
    ):
        return None
    try:
        proxy = urlsplit(read().get("https", ""))
        if (
            proxy.scheme == "http"
            and proxy.hostname in ("127.0.0.1", "::1")
            and proxy.port
            and proxy.username is None
            and proxy.path in ("", "/")
            and not proxy.query
            and not proxy.fragment
            and not urllib.request.proxy_bypass_macosx_sysconf(host)
        ):
            return proxy.geturl()
    except (OSError, ValueError):
        pass
    return None


def _pool(host, port, ip, api):
    if port == 80:
        return (_TunnelHTTPPool if ip is None else urllib3.HTTPConnectionPool)(
            ip or host, port
        )
    tls = dict(
        server_hostname=host,
        assert_hostname=host,
        cert_reqs="CERT_REQUIRED",
        ca_certs=certifi.where(),
    )
    if ip is None:
        return _TunnelHTTPSPool(host, port, **tls)
    if not api and (proxy := _system_proxy(host)):
        # CONNECT to the validated public IP. TLS and Host still use the domain.
        system_proxy_seen.set()
        return urllib3.ProxyManager(proxy, **tls).connection_from_host(
            ip, port, "https"
        )
    return urllib3.HTTPSConnectionPool(ip, port, **tls)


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
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        _check_public(host, literal)
    ips = _addresses(host, port)
    tunnel = _fake_domain(host, ips)
    if not tunnel:
        for ip in ips:
            _check_public(host, ip)
    path = quote(u.path or "/", safe="/%:@!$&'()*+,;=-._~") + (
        "?" + quote(u.query, safe="/%?:@!$&'()*+,;=[]-._~") if u.query else ""
    )
    return host, port, None if tunnel else str(ips[0]), path


def _read(
    url,
    headers=None,
    limit=8 * 1024**2,
    media=False,
    path=None,
    check=None,
    probe=False,
    api=None,
    youtube=False,
    payload=None,
):
    start = time.monotonic()
    for _ in range(6):
        if check:
            check()
        if youtube:
            parsed = urlsplit(url)
            if parsed.scheme != "https" or parsed.hostname not in (
                "www.youtube.com",
                "youtube.com",
                "m.youtube.com",
                "youtubei.googleapis.com",
            ):
                raise ValueError("拒绝 YouTube 站外请求")
            if payload is not None and parsed.path not in (
                "/youtubei/v1/player",
                "/youtubei/v1/next",
            ):
                raise ValueError("拒绝未知 YouTube 接口")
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
            } or (
                youtube
                and key.lower()
                in {
                    "x-youtube-client-name",
                    "x-youtube-client-version",
                    "x-goog-visitor-id",
                    "x-youtube-bootstrap-logged-in",
                }
            ):
                h[key] = value
        if youtube and payload is not None:
            h["Content-Type"] = "application/json"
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
        pool = _pool(host, port, ip, api)
        try:
            r = pool.urlopen(
                "POST" if api or payload is not None else "GET",
                request_path,
                body=api[1] if api else payload,
                headers=h,
                redirect=False,
                retries=False,
                preload_content=False,
                timeout=urllib3.Timeout(connect=6, read=45 if api else 12),
            )
            try:
                if r.status in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                    if api or payload is not None:
                        raise ValueError("接口请求不可重定向")
                    url = urljoin(url, r.headers["Location"])
                    continue
                if not 200 <= r.status < 300:
                    raise RequestError(
                        f"{host} 返回 HTTP {r.status}，请确认内容公开可访问", r.status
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
                            raise RequestError("下载超时")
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
                    re.IGNORECASE,
                )
                return Response(
                    url,
                    bytes(data),
                    charset.group(1) if charset else "utf-8",
                    {"Content-Type": r.headers.get("Content-Type", "")},
                )
            finally:
                r.close()
        except urllib3.exceptions.HTTPError as e:
            raise RequestError(
                f"{host} 请求失败（{type(e).__name__}），请检查网络或平台访问限制"
            ) from None
        finally:
            pool.close()
    raise RequestError("重定向超过 5 次")


def youtube_request(url, *, headers=None, payload=None):
    return _read(url, headers, youtube=True, payload=payload)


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
