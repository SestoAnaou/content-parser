"""Static articles. Keep arbitrary image origins as metadata, never fetch them."""

import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from .. import net
from .common import absolute


def meta(soup, *keys: str) -> str:
    for key in keys:
        tag = soup.find("meta", property=key) or soup.find("meta", attrs={"name": key})
        if tag and tag.get("content"):
            return tag["content"].strip()
    return ""


def fetch(cid: str, url: str) -> dict:
    response = net.get(url)
    if b"\0" in response.content[:1024]:
        raise ValueError("此链接指向二进制文件，请上传本地音视频或使用文章链接")
    soup = BeautifulSoup(response.text, "lxml")
    title = meta(soup, "og:title", "twitter:title") or (
        soup.title.get_text(strip=True) if soup.title else ""
    )
    if re.search(
        r"(captcha|just a moment|access denied|安全验证|登录后查看)", title, re.I
    ):
        raise ValueError("网页要求验证或登录，无法公开读取")
    author = meta(soup, "author", "article:author")
    published = meta(soup, "article:published_time", "date", "pubdate")
    if not published and (stamp := soup.find("time", datetime=True)):
        published = stamp["datetime"]
    og_image = meta(soup, "og:image", "twitter:image")
    for tag in soup.select(
        "title, script, style, nav, header nav, footer, aside, form, noscript, template, iframe, [hidden]"
    ):
        tag.decompose()
    main = soup.find("article") or soup.find("main") or soup.body or soup
    if not title and (heading := main.find("h1")):
        title = heading.get_text(" ", strip=True)
    paragraphs = [
        n.get_text(" ", strip=True)
        for n in main.select("h1,h2,h3,h4,p,pre,blockquote,li")
        if not n.find_parent(["li", "blockquote", "pre"])
    ]
    body = "\n\n".join(filter(None, paragraphs))
    if len(body) < 40:
        body = main.get_text("\n", strip=True)
    if not body:
        raise ValueError("未提取到静态文章正文，请检查页面是否需要登录或动态加载")
    images = [
        absolute(urljoin(response.url, i["src"])) for i in main.select("img[src]")[:100]
    ]
    chapters = [
        dict(title=h.get_text(" ", strip=True)) for h in main.select("h2,h3")[:200]
    ]
    host = urlsplit(response.url).hostname
    cover = absolute(urljoin(response.url, og_image)) if og_image else ""
    links = list(dict.fromkeys(filter(None, [cover, *images])))
    same_site = [
        u
        for u in links
        if urlsplit(u).hostname == host
        and not urlsplit(u).path.lower().endswith(".svg")
    ]
    return dict(
        images=same_site[:8],
        article_host=host,
        remote_images=links,
        title=title or urlsplit(url).hostname,
        author=author,
        body=body,
        published=published,
        chapters=chapters,
        remote_cover=absolute(urljoin(response.url, og_image))
        if og_image
        else next(filter(None, images), ""),
        raw=dict(
            title=title,
            author=author,
            published=published,
            images=list(filter(None, images)),
        ),
    )
