"""Exercise the four UIs using a disposable, offline library."""

from tempfile import TemporaryDirectory
import os
import subprocess
import sys
import time
import socket

import httpx
from playwright.sync_api import sync_playwright


def run():
    with TemporaryDirectory() as tmp, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        base = "http://127.0.0.1:" + str(port)
        env = dict(os.environ, PARSER_DATA=tmp)
        env.pop("OPENAI_API_KEY", None)
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "parserapp.main:app",
                "--port",
                str(port),
                "--log-level",
                "error",
            ],
            env=env,
        )
        try:
            for _ in range(100):
                try:
                    if httpx.get(base + "/api/status", trust_env=False).is_success:
                        break
                except httpx.TransportError:
                    time.sleep(0.1)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome", headless=True)
                page = browser.new_page(
                    locale="ja-JP", viewport={"width": 900, "height": 700}
                )
                page.set_default_timeout(4000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(base)
                page.wait_for_selector("#text")
                assert page.locator("html").get_attribute("lang") == "ja"
                page.click("#toggleOrigins")
                assert page.is_hidden("#originList")
                page.reload()
                page.wait_for_selector("#text")
                assert page.is_hidden("#originList")
                page.click("#toggleOrigins")
                assert page.is_visible("#originList")
                page.fill("#text", "知识库")
                for code, heading in [
                    ("en", "New import"),
                    ("ko", "새로 가져오기"),
                    ("zh", "新建解析"),
                    ("ja", "新規取り込み"),
                    ("auto", "新規取り込み"),
                ]:
                    page.click("#settingsTab")
                    page.select_option("#language", code)
                    page.wait_for_selector("#runtime > div")
                    for mode in ["dark", "light"]:
                        button = page.locator(f"[data-mode={mode}]")
                        button.click()
                        assert button.get_attribute("aria-pressed") == "true"
                        assert page.locator("html").get_attribute("data-theme") == mode
                    page.click("#homeTab")
                    assert page.locator("#home h1").inner_text() == heading
                    assert page.input_value("#text") == "知识库"
                    for selector in [
                        "#libraryTab",
                        "#tasksTab",
                        "#settingsTab",
                        "#homeTab",
                    ]:
                        page.click(selector)
                        for width in (1160, 880, 390):
                            page.set_viewport_size({"width": width, "height": 750})
                            assert page.evaluate(
                                "document.documentElement.scrollWidth<=innerWidth"
                            ), (code, selector, width)
                        if (
                            os.getenv("SCREENSHOTS")
                            and code in ("en", "ja", "ko")
                            and selector == "#settingsTab"
                        ):
                            page.set_viewport_size({"width": 1120, "height": 830})
                            page.screenshot(path="build/" + code + ".png")
                    page.reload()
                    page.wait_for_selector("#text")
                    assert page.locator("#home h1").inner_text() == heading
                    page.fill("#text", "知识库")
                    print("ok", code, flush=True)
                assert not errors, errors
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    run()
