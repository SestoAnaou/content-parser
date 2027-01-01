"""Exercise the shipped binary in an isolated user profile on a clean runner."""

import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def wait_for(fn, label, timeout=60):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = fn()
        if result:
            return result
        time.sleep(0.25)
    raise TimeoutError(label)


def exercise(playwright, binary, profile, video, first):
    # Only the test harness requests a temporary local Chromium debug port.
    port_file = profile / "DevToolsActivePort"
    port_file.unlink(missing_ok=True)
    child = subprocess.Popen(
        [str(binary), f"--user-data-dir={profile}", "--remote-debugging-port=0"]
    )
    try:

        def port():
            if child.poll() is not None:
                raise RuntimeError(f"Early exit: {child.returncode}")
            if port_file.is_file() and (lines := port_file.read_text().splitlines()):
                return lines[0]

        address = "http://127.0.0.1:" + wait_for(port, "debugging port")

        def renderer_ready():
            if child.poll() is not None:
                raise RuntimeError(f"Early exit: {child.returncode}")
            with urllib.request.urlopen(address + "/json/list", timeout=5) as response:
                targets = json.load(response)
            return any(
                t["type"] == "page" and t["url"].startswith("http://127.0.0.1:")
                for t in targets
            )

        wait_for(renderer_ready, "application navigation")
        browser = playwright.chromium.connect_over_cdp(address)

        inspector = browser.new_browser_cdp_session()

        def window():
            # Drive Playwright's sync event loop while the local engine starts.
            inspector.send("Target.getTargets")
            for context in browser.contexts:
                for page in context.pages:
                    if page.url.startswith("http://127.0.0.1:"):
                        return page

        page = wait_for(window, "desktop window")
        page.set_default_timeout(30000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "console",
            lambda msg: print("renderer:", msg.text) if msg.type == "error" else None,
        )
        page.on("requestfailed", lambda r: print("request failed", r.url, r.failure))
        print(
            "Window loaded",
            page.title(),
            "desktop bridge:",
            page.evaluate("!!window.shiyeDesktop"),
        )
        page.wait_for_selector("#text")
        assert page.evaluate(
            "typeof require === 'undefined' && typeof process === 'undefined'"
        )
        assert page.locator("#quickSearch kbd").inner_text().startswith("Ctrl")
        url = page.url.split("#")[0]
        try:
            urllib.request.urlopen(url + "api/status", timeout=5)
            raise AssertionError("Local service accepted an unauthenticated request")
        except urllib.error.HTTPError as error:
            assert error.code == 403
        if first:
            page.click("#settingsTab")
            page.wait_for_selector("#runtime > div")
            version = json.loads((ROOT / "desktop/package.json").read_text())["version"]
            assert page.locator("#version").inner_text() == version
            assert str(profile) in page.locator("#runtime").inner_text()
            assert "RapidOCR" in page.locator("#runtime").inner_text()
            assert "fake-IP" in page.locator("#runtime").inner_text()
            status = page.evaluate("async () => (await fetch('/api/status')).json()")
            assert status["youtube_backend"] and not status["fake_ip_seen"]
            assert (binary.parent / "resources/Licenses/yt-dlp/LICENSE").is_file()
            assert page.evaluate("window.shiyeDesktop.version") == version
            for language in ("en", "ja", "ko", "zh"):
                page.select_option("#language", language)
                assert page.locator("html").get_attribute("lang").startswith(language)
            page.click("[data-mode=dark]")
            page.click("#defaultKeep")
            page.keyboard.press("Control+3")
            page.wait_for_selector("#taskList")
            page.keyboard.press("Control+n")
            page.wait_for_selector("#text:focus")
            page.click("#toggleOrigins")
            page.fill("#text", "https://www.youtube.com/watch?v=abcdefghijk")
            page.locator("#identified", has_text="YouTube").wait_for()
            page.fill("#text", "")
        else:
            width = page.evaluate("window.outerWidth")
            assert abs(width - 952) <= 24, width
            assert page.locator("html").get_attribute("lang") == "zh-Hans"
            assert page.locator("html").get_attribute("data-theme") == "dark"
            assert page.is_hidden("#originList")
            page.wait_for_selector("#latest article")
        assert page.is_checked("#keep")
        page.set_input_files("#file", video)
        page.click("#submit")
        try:
            page.wait_for_selector("#detail #edit", timeout=90000)
        except Exception:
            print(page.locator("body").inner_text()[:900], flush=True)
            raise
        print("Parsed local media", flush=True)
        page.wait_for_selector("#hero")
        page.wait_for_function("document.querySelector('#hero').naturalWidth > 0")
        page.locator("[data-time]").first.click()
        assert page.locator("#strip .chosen").count() == 1
        assert page.locator("#source .line span").first.inner_text()
        assert page.locator("#player").count() == 1
        if not first:
            assert "缓存命中" in page.locator("#detail").inner_text()
        exported = page.evaluate("""async () => {
          const links = [...document.querySelectorAll('.detailBar a[download]')]
          const results = await Promise.all(links.map(async a => (await fetch(a.href)).text()))
          return results[0].includes('## 转写') && JSON.parse(results[1])[0].transcript.length > 0
        }""")
        assert exported
        page.keyboard.press("Control+k")
        page.wait_for_selector("input[name=q]:focus")
        page.wait_for_selector("#results article")
        assert not errors, errors
        page.close()
        child.wait(timeout=20)

        def engine_closed():
            try:
                urllib.request.urlopen(url + "api/status", timeout=2)
            except urllib.error.HTTPError:
                return False
            except urllib.error.URLError:
                return True
            return False

        wait_for(engine_closed, "engine shutdown", timeout=15)
        settings = json.loads((profile / "Library/preferences.json").read_text())
        assert (
            settings["bounds"]["width"] >= 880 and settings["bounds"]["height"] >= 620
        )
        assert settings["language"] == "zh"
        if first:
            # Restore a distinct user-selected size on the second launch.
            settings["bounds"] = {"x": 24, "y": 24, "width": 952, "height": 680}
            settings["maximized"] = False
            (profile / "Library/preferences.json").write_text(
                json.dumps(settings), encoding="utf-8"
            )
        print(
            "Passed:",
            sys.platform,
            "new profile" if first else "window restore and cache",
            flush=True,
        )
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=15)


def main():
    binary = Path(sys.argv[1]).resolve(strict=True)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
        profile = Path(tmp) / "Shiye Profile"
        profile.mkdir()
        video = Path(tmp) / "语音 test.mp4"
        ffmpeg = next(
            (binary.parent / "resources/engine/_internal/imageio_ffmpeg/binaries").glob(
                "ffmpeg-*"
            )
        )
        subprocess.run(
            [
                ffmpeg,
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=320x240:rate=15:duration=5.59",
                "-i",
                ROOT / "models/sensevoice/zh.wav",
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                "-shortest",
                video,
            ],
            check=True,
        )
        for first in (True, False):
            exercise(playwright, binary, profile, video, first)


if __name__ == "__main__":
    main()
