from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

DOUYIN_HOSTS = {"douyin.com", "www.douyin.com", "v.douyin.com"}
PROVIDERS = (
    ("SnapFrom", "https://snapfrom.com/douyin-video-downloader/", re.compile(r"^download$", re.I)),
    ("FetchPan", "https://fetchpan.com/downloaders/douyin", re.compile(r"download free", re.I)),
    ("Cunyinghe", "https://cunyinghe.com/en/douyin-video-download", re.compile(r"find files", re.I)),
    ("SaveTik", "https://savetik.io/vi/douyin-video-downloader", re.compile(r"download|tải xuống", re.I)),
)


def _first_visible(locator):
    for i in range(min(locator.count(), 40)):
        item = locator.nth(i)
        try:
            if item.is_visible() and item.is_enabled():
                return item
        except Exception:
            pass
    return None


def _input(page):
    for selector in ('input.search__input', 'input[type="url"]', 'input[type="text"]', "textarea"):
        item = _first_visible(page.locator(selector))
        if item is not None:
            return item
    return None


def _button(page, pattern):
    items = page.get_by_role("button")
    for i in range(min(items.count(), 50)):
        item = items.nth(i)
        try:
            if item.is_visible() and item.is_enabled() and pattern.search((item.inner_text() or "").strip()):
                return item
        except Exception:
            pass
    return None


def _result_option(page):
    # Only select visible video/MP4 results, never audio-only choices.
    items = page.get_by_role("button")
    for i in range(min(items.count(), 80)):
        item = items.nth(i)
        try:
            label = (item.inner_text() or "").strip().casefold()
            if item.is_visible() and item.is_enabled() and not ("mp3" in label or "audio" in label):
                if re.search(r"mp4|download|save|tải|hd|video", label) and not re.search(r"find files|download free|paste|copy link", label):
                    return item
        except Exception:
            pass
    links = page.locator("a[href]")
    for i in range(min(links.count(), 100)):
        item = links.nth(i)
        try:
            href = item.get_attribute("href") or ""
            label = (item.inner_text() or "").strip().casefold()
            if item.is_visible() and not ("mp3" in label or "audio" in label):
                if item.get_attribute("download") is not None or re.search(r"\.mp4(?:$|[?#])|download|snapcdn", href, re.I) or re.search(r"mp4|download|save|tải|hd|video", label, re.I):
                    return item
        except Exception:
            pass
    return None


def download_via_savetik_ui(source_url: str, expected_video_id: str, output_path: str | Path) -> dict:
    """Try public downloader forms through their visible UI only; stop at verification gates."""
    parsed = urlsplit(source_url)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in DOUYIN_HOSTS:
        raise ValueError("Public downloader fallback only accepts HTTPS Douyin URLs.")
    if not re.fullmatch(r"\d{8,30}", str(expected_video_id or "")):
        raise ValueError("A numeric Douyin video ID is required.")
    try:
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright
    except ImportError as exc:
        raise RuntimeError("Playwright is required for public browser download fallback.") from exc

    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.unlink(missing_ok=True)
    failures = []
    gates = ("verify you are human", "checking your browser", "captcha", "turnstile", "access denied", "unusual traffic")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            for name, url, submit_re in PROVIDERS:
                context = browser.new_context(accept_downloads=True)
                page = context.new_page()
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    page.locator("body").wait_for(state="visible", timeout=15000)
                    page.wait_for_timeout(1000)
                    body = (page.locator("body").inner_text() or "").casefold()
                    if any(g in body for g in gates):
                        failures.append(f"{name}: verification/access gate; skipped")
                        continue
                    box = _input(page)
                    if box is None:
                        failures.append(f"{name}: input not found")
                        continue
                    box.fill(source_url)
                    submit = _button(page, submit_re)
                    if submit is None:
                        failures.append(f"{name}: normal submit button not found")
                        continue
                    submit.click()
                    page.wait_for_timeout(5000)
                    body = (page.locator("body").inner_text() or "").casefold()
                    if any(g in body for g in gates):
                        failures.append(f"{name}: verification/access gate after submit; skipped")
                        continue
                    target = _result_option(page)
                    if target is None:
                        failures.append(f"{name}: no visible MP4/video option")
                        continue
                    try:
                        with page.expect_download(timeout=30000) as info:
                            target.click()
                        download = info.value
                        suggested = download.suggested_filename or f"douyin-{expected_video_id}.mp4"
                        download.save_as(str(dest))
                    except PlaywrightTimeoutError:
                        failures.append(f"{name}: no browser download event")
                        continue
                    if not dest.is_file() or dest.stat().st_size < 1024:
                        dest.unlink(missing_ok=True)
                        failures.append(f"{name}: file missing/too small")
                        continue
                    with dest.open("rb") as f:
                        header = f.read(64)
                    if b"ftyp" not in header:
                        dest.unlink(missing_ok=True)
                        failures.append(f"{name}: result is not MP4")
                        continue
                    return {
                        "local_path": str(dest),
                        "download_method": f"{name} public UI via Playwright",
                        "suggested_filename": suggested,
                        "savetik_used": name == "SaveTik",
                        "public_provider": name,
                    }
                except Exception as exc:
                    failures.append(f"{name}: {type(exc).__name__}: {exc}")
                    dest.unlink(missing_ok=True)
                finally:
                    context.close()
        finally:
            browser.close()
    raise RuntimeError("No public downloader returned a normal MP4. " + " | ".join(failures[-8:]))
