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
    for i in range(min(items.count(), 60)):
        item = items.nth(i)
        try:
            if item.is_visible() and item.is_enabled() and pattern.search((item.inner_text() or "").strip()):
                return item
        except Exception:
            pass
    return None


def _is_direct_mp4(href: str) -> bool:
    parsed = urlsplit(href)
    return parsed.scheme in {"https", "http"} and bool(re.search(r"\.mp4(?:$|[?#])", parsed.path, re.I))


def _save_response(response, dest: Path) -> bool:
    try:
        if response.status != 200:
            return False
        ctype = (response.headers.get("content-type") or "").lower()
        body = response.body()
        if len(body) < 1024 or (b"ftyp" not in body[:128] and "video/mp4" not in ctype):
            return False
        if b"ftyp" not in body[:128]:
            return False
        dest.write_bytes(body)
        return True
    except Exception:
        return False


def _direct_mp4_links(page):
    found = []
    links = page.locator("a[href]")
    for i in range(min(links.count(), 200)):
        item = links.nth(i)
        try:
            href = item.get_attribute("href") or ""
            if item.is_visible() and _is_direct_mp4(href):
                found.append(href)
        except Exception:
            pass
    return list(dict.fromkeys(found))


def download_via_savetik_ui(source_url: str, expected_video_id: str, output_path: str | Path) -> dict:
    """Try public downloader forms through visible UI and public direct MP4 links only."""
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
                captured = []

                def on_response(response):
                    ctype = (response.headers.get("content-type") or "").lower()
                    if "video/mp4" in ctype or ".mp4" in response.url.lower():
                        captured.append(response)

                page.on("response", on_response)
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

                    # Some services expose the MP4 as a public anchor rather than a browser download.
                    for href in _direct_mp4_links(page):
                        try:
                            response = context.request.get(href, timeout=30000)
                            if response.status == 200:
                                data = response.body()
                                if len(data) >= 1024 and b"ftyp" in data[:128]:
                                    dest.write_bytes(data)
                                    return {
                                        "local_path": str(dest),
                                        "download_method": f"{name} public MP4 link",
                                        "suggested_filename": f"douyin-{expected_video_id}.mp4",
                                        "savetik_used": name == "SaveTik",
                                        "public_provider": name,
                                    }
                        except Exception:
                            pass

                    # Click the visible video/download result and accept either a download or a new tab.
                    candidates = page.locator("a[download], a[href*='.mp4'], button")
                    for i in range(min(candidates.count(), 80)):
                        item = candidates.nth(i)
                        try:
                            if not item.is_visible() or not item.is_enabled():
                                continue
                            label = (item.inner_text() or "").strip().casefold()
                            href = item.get_attribute("href") or ""
                            if "mp3" in label or "audio" in label:
                                continue
                            if not (_is_direct_mp4(href) or item.get_attribute("download") is not None or re.search(r"mp4|download|save|tải|hd|video", label)):
                                continue
                            try:
                                with page.expect_download(timeout=7000) as info:
                                    item.click(timeout=5000)
                                download = info.value
                                download.save_as(str(dest))
                                if dest.is_file() and dest.stat().st_size >= 1024:
                                    with dest.open("rb") as f:
                                        if b"ftyp" in f.read(128):
                                            return {
                                                "local_path": str(dest),
                                                "download_method": f"{name} public UI via Playwright",
                                                "suggested_filename": download.suggested_filename or f"douyin-{expected_video_id}.mp4",
                                                "savetik_used": name == "SaveTik",
                                                "public_provider": name,
                                            }
                            except PlaywrightTimeoutError:
                                pass
                            page.wait_for_timeout(1500)
                            for href2 in _direct_mp4_links(page):
                                try:
                                    response = context.request.get(href2, timeout=30000)
                                    data = response.body() if response.status == 200 else b""
                                    if len(data) >= 1024 and b"ftyp" in data[:128]:
                                        dest.write_bytes(data)
                                        return {
                                            "local_path": str(dest),
                                            "download_method": f"{name} public MP4 link after UI action",
                                            "suggested_filename": f"douyin-{expected_video_id}.mp4",
                                            "savetik_used": name == "SaveTik",
                                            "public_provider": name,
                                        }
                                except Exception:
                                    pass
                        except Exception:
                            continue

                    for response in reversed(captured):
                        if _save_response(response, dest):
                            return {
                                "local_path": str(dest),
                                "download_method": f"{name} public MP4 response",
                                "suggested_filename": f"douyin-{expected_video_id}.mp4",
                                "savetik_used": name == "SaveTik",
                                "public_provider": name,
                            }
                    failures.append(f"{name}: no public MP4 link or download response")
                except Exception as exc:
                    failures.append(f"{name}: {type(exc).__name__}: {exc}")
                    dest.unlink(missing_ok=True)
                finally:
                    context.close()
        finally:
            browser.close()
    raise RuntimeError("No public downloader returned a normal MP4. " + " | ".join(failures[-8:]))
