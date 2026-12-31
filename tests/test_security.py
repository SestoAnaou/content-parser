import pytest
from parserapp import net


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://public.org",
        "http://localhost:81",
        "http://127.0.0.1",
        "http://[::1]",
        "http://192.168.1.1",
        "http://169.254.169.254/latest",
        "http://10.0.0.1",
        "https://user@public.org",
        "https://2130706433",
        "http://[::ffff:7f00:1]",
        "http://224.0.0.1",
        "http://[fe80::1%25en0]/",
        "http://[64:ff9b::7f00:1]/",
    ],
)
def test_blocked(url):
    with pytest.raises((ValueError, OSError)):
        net.target(url)


def test_disallowed_media():
    with pytest.raises(ValueError, match="许可"):
        net.target("https://evil-douyin.com/", True)


def test_dns_rebinding_and_redirect(monkeypatch):
    def lookup(host, port, **kwargs):
        return [
            (None, None, None, None, (ip, port))
            for ip in {
                "mixed.com": ["8.8.8.8", "10.0.0.1"],
                "public.com": ["8.8.8.8"],
                "private.com": ["192.168.1.2"],
            }[host]
        ]

    monkeypatch.setattr(net.socket, "getaddrinfo", lookup)
    with pytest.raises(ValueError):
        net.target("https://mixed.com")

    class Redirect:
        status = 302
        headers = {"Location": "https://private.com/"}

        def close(self):
            pass

    class Pool:
        def __init__(self, ip, port, **opts):
            assert ip == "8.8.8.8" and opts["assert_hostname"] == "public.com"

        def urlopen(self, method, url, **opts):
            assert opts["headers"]["Host"] == "public.com" and not opts["redirect"]
            return Redirect()

        def close(self):
            pass

    monkeypatch.setattr(net.urllib3, "HTTPSConnectionPool", Pool)
    with pytest.raises(ValueError, match="内网"):
        net.resolve("https://public.com/")


def test_article_redirect_and_model_endpoint():
    with pytest.raises(ValueError, match="站外"):
        net.target("https://cdn.example.com/image.jpg", "example.com")
    with pytest.raises(ValueError, match="内网"):
        net.complete("https://127.0.0.1/", "dummy", {})
