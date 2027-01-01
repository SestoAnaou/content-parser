"""No network access, including when yt-dlp is installed."""

from threading import Event
from unittest.mock import Mock

import pytest

from parserapp import net


def dns(monkeypatch, *answers):
    def lookup(host, port, **kwargs):
        return [(None, None, None, None, (address, port)) for address in answers]

    monkeypatch.setattr(net.socket, "getaddrinfo", lookup)


@pytest.mark.parametrize(
    "answers",
    [
        ["198.18.0.0"],
        ["198.19.255.255"],
        ["198.18.0.1", "198.19.7.5"],
    ],
)
def test_all_fake(monkeypatch, answers):
    dns(monkeypatch, *answers)
    assert net.target("https://www.youtube.com/watch?v=test") == (
        "www.youtube.com",
        443,
        None,
        "/watch?v=test",
    )


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "192.168.1.1",
        "10.0.0.1",
        "172.31.0.1",
        "169.254.169.254",
        "100.64.0.3",
        "::1",
        "::ffff:198.18.0.1",
        "fc00::1",
        "fe80::3",
        "192.0.2.1",
    ],
)
def test_internal_alone_and_mixed(monkeypatch, address):
    for answers in ((address,), ("198.19.1.1", address), (address, "198.18.0.1")):
        dns(monkeypatch, *answers)
        with pytest.raises(ValueError, match="内网"):
            net.target("https://example.org/")


@pytest.mark.parametrize(
    "host",
    [
        "198.18.0.1",
        "198.19.1.2.",
        "0xc6120001",
        "3323068417",
        "198.18.1",
        "0306.022.0.1",
        "[::ffff:198.18.0.1]",
        "localhost",
    ],
)
def test_fake_literal_is_never_a_domain(monkeypatch, host):
    dns(monkeypatch, "198.18.0.1")
    with pytest.raises(ValueError, match="内网"):
        net.target("https://" + host)


def test_public_pinning_and_mixed_public(monkeypatch):
    dns(monkeypatch, "8.8.8.8", "1.1.1.1")
    assert net.target("https://example.org/")[2] == "8.8.8.8"
    dns(monkeypatch, "8.8.8.8", "198.18.0.1")
    with pytest.raises(ValueError, match="内网"):
        net.target("https://example.org/")
    dns(monkeypatch)
    with pytest.raises(ValueError, match="DNS"):
        net.target("https://example.org/")


@pytest.mark.parametrize("new", ["192.168.1.1", "127.0.0.1", "8.8.8.8", "fe80::1"])
def test_dns_change_during_connect(monkeypatch, new):
    answers = iter(["198.18.0.1", new])
    monkeypatch.setattr(
        net.socket,
        "getaddrinfo",
        lambda h, p, **kw: [(None, None, None, None, (next(answers), p))],
    )
    monkeypatch.setattr(
        net.socket, "socket", lambda *_: pytest.fail("unchecked connection")
    )
    with pytest.raises(ValueError, match="DNS"):
        net.get("https://example.org/")


def test_domain_pool_sni_and_connection_lookup(monkeypatch, caplog):
    dns(monkeypatch, "198.18.1.2")
    monkeypatch.setattr(net, "fake_ip_seen", Event())
    sock = Mock()
    monkeypatch.setattr(net.socket, "socket", lambda *_: sock)
    caplog.set_level("INFO", logger="parserapp.net")

    def send(pool, method, path, **kw):
        assert pool.host == kw["headers"]["Host"] == "www.youtube.com"
        assert pool.assert_hostname == pool.conn_kw["server_hostname"] == pool.host
        assert pool.cert_reqs == "CERT_REQUIRED" and not kw["redirect"]
        dns(monkeypatch, "198.19.2.3")
        conn = pool._new_conn()
        conn.timeout = 6
        assert conn._new_conn() is sock
        sock.connect.assert_called_once_with(("198.19.2.3", 443))
        return Mock(status=200, headers={})

    monkeypatch.setattr(net._TunnelHTTPSPool, "urlopen", send)
    net.resolve("https://www.youtube.com/watch?v=secret")
    assert net.fake_ip_seen.is_set()
    assert "fake-IP" in caplog.text and "secret" not in caplog.text


@pytest.mark.parametrize(
    "destination",
    [
        "http://198.18.0.1/",
        "https://offsite.org/",
        "https://www.youtube.com:8080/",
        "file:///tmp/data",
    ],
)
def test_tunnel_media_redirect_checks(monkeypatch, destination):
    dns(monkeypatch, "198.19.1.5")
    monkeypatch.setattr(
        net._TunnelHTTPSPool,
        "urlopen",
        lambda *a, **kw: Mock(status=302, headers={"Location": destination}),
    )
    with pytest.raises(ValueError):
        net.get("https://www.youtube.com/sub", media=True)


def test_extractor_http_boundary(monkeypatch):
    dns(monkeypatch, "8.8.8.8")

    def send(pool, method, path, **kwargs):
        assert method == "POST" and kwargs["body"] == b"{}"
        assert not {"cookie", "authorization", "proxy-authorization"} & {
            k.lower() for k in kwargs["headers"]
        }
        return Mock(
            status=307, headers={"Location": "https://www.youtube.com/youtubei/v1/next"}
        )

    monkeypatch.setattr(net.urllib3.HTTPSConnectionPool, "urlopen", send)
    with pytest.raises(ValueError, match="重定向"):
        net.youtube_request(
            "https://www.youtube.com/youtubei/v1/player",
            payload=b"{}",
            headers={
                "Cookie": "fake",
                "Authorization": "fake",
                "Proxy-Authorization": "fake",
            },
        )
    for target in [
        "https://www.youtube.com.evil.org/",
        "http://www.youtube.com/",
        "https://127.0.0.1/",
    ]:
        with pytest.raises(ValueError, match="站外"):
            net.youtube_request(target)
    with pytest.raises(ValueError, match="未知"):
        net.youtube_request("https://www.youtube.com/write", payload=b"{}")


def system_proxy(monkeypatch, proxy, bypass=False):
    monkeypatch.setattr(
        net.urllib.request,
        "getproxies_macosx_sysconf",
        lambda: {"https": proxy},
        raising=False,
    )
    monkeypatch.setattr(
        net.urllib.request,
        "proxy_bypass_macosx_sysconf",
        lambda host: bypass,
        raising=False,
    )


@pytest.mark.parametrize(
    "value",
    [
        "http://192.168.1.1:8080",
        "http://host.example:1234",
        "http://user:pass@127.0.0.1:3128",
        "http://127.0.0.1:8080/path",
        "socks5://127.0.0.1:1234",
    ],
)
def test_proxy_not_from_remote_or_env(monkeypatch, value):
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1234")
    system_proxy(monkeypatch, value)
    assert net._system_proxy("www.youtube.com") is None


def test_local_proxy_pins_ip_and_respects_exclusions(monkeypatch):
    system_proxy(monkeypatch, "http://127.0.0.1:3128")
    monkeypatch.setattr(net, "system_proxy_seen", Event())
    host, ip = "www.youtube.com", "8.8.8.8"
    pool = net._pool(host, 443, ip, None)
    assert pool._tunnel_host == ip and pool.assert_hostname == host
    assert pool.conn_kw["server_hostname"] == host and pool.cert_reqs == "CERT_REQUIRED"
    assert net.system_proxy_seen.is_set()
    assert net._pool(host, 443, ip, ("key", b"{}")).proxy is None
    assert net._pool(host, 443, None, None).proxy is None
    assert net._system_proxy("notyoutube.com") is None
    system_proxy(monkeypatch, "http://127.0.0.1:3128", bypass=True)
    assert net._system_proxy(host) is None
