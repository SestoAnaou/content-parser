"""Optional smoke test against the sample library created by acceptance.py."""

import os
from playwright.sync_api import sync_playwright

base = "http://127.0.0.1:" + os.getenv("PORT", "8765")
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(locale="zh-CN", viewport={"width": 1280, "height": 920})
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(base)
    page.wait_for_selector("#latest article")
    page.screenshot(path="data/home.png")
    page.fill("#text", "分享视频 https://v.douyin.com/xtSAQe48Lfw/")
    page.locator("#identified", has_text="抖音").wait_for()
    page.click("#submit")
    page.wait_for_selector("#hero")
    page.wait_for_function('document.querySelector("#hero").naturalWidth > 0')
    page.screenshot(path="data/detail.png")
    page.locator("button[data-time]").last.click()
    assert page.locator("#strip .chosen").inner_text() != "封面"
    jump = page.locator("#notes [data-seek]").first
    jump.click()
    assert page.locator("#strip .chosen").inner_text() != "封面"
    assert page.locator("#source [data-time][aria-current]").count() == 1
    page.click("#edit")
    page.wait_for_selector("#editor")
    page.click("#close")
    page.click("#libraryTab")
    page.wait_for_selector("#results article")
    page.click("#filterToggle")
    page.select_option("[name=platform]", "douyin")
    page.locator("#count", has_text="2 条").wait_for()
    page.click("#selectAll")
    with page.expect_download() as d:
        page.locator("#batch a").first.click()
    assert d.value.suggested_filename.endswith(".md")
    page.click("#theme")
    page.set_viewport_size({"width": 390, "height": 844})
    page.screenshot(path="data/mobile.png")
    for view in ["#libraryTab", "#homeTab"]:
        page.click(view)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    browser.close()
    print(
        "Chrome desktop, cache, gallery, notes editor, platform filter, batch download, theme and mobile checks passed."
    )
