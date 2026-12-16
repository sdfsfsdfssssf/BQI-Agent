from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

DOUYIN_HOSTS = {"douyin.com", "www.douyin.com", "v.douyin.com"}
def export_anonymous_douyin_cookies(source_url: str, cookie_file: str | Path) -> bool:
    """Create a short-lived cookie jar from an ordinary anonymous public-page visit.

    Never logs in, imports browser profiles, solves challenges, or continues past
    CAPTCHA/access-denied pages. Cookies remain scoped to Douyin domains.
    """
    from playwright.sync_api import sync_playwright

    target = Path(cookie_file)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            context = browser.new_context(
                locale="zh-CN",
                user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/140.0.0.0 Safari/537.36"),
            )
            page = context.new_page()
            try:
                page.goto(source_url, wait_until="domcontentloaded", timeout=12000)
            except Exception:
                # A partial public page may still have set ordinary guest cookies.
                pass
            # Let ordinary public-page JavaScript finish issuing guest cookies.
            # This is a bounded wait, not a challenge/login interaction.
            page.wait_for_timeout(1500)
            try:
                body = (page.locator("body").inner_text(timeout=2000) or "").casefold()
            except Exception:
                body = ""
            blocked = ("verify you are human", "captcha", "turnstile", "access denied",
                       "unusual traffic", "security check", "安全验证")
            if any(term in body for term in blocked):
                return False
            cookies = context.cookies(["https://www.douyin.com", "https://douyin.com"])
            rows = ["# Netscape HTTP Cookie File"]
            for cookie in cookies:
                domain = str(cookie.get("domain") or "")
                name = str(cookie.get("name") or "")
                value = str(cookie.get("value") or "")
                path = str(cookie.get("path") or "/")
                if not domain.endswith("douyin.com") or not name or any(c in value for c in "\r\n\t"):
                    continue
                include_subdomains = "TRUE" if domain.startswith(".") else "FALSE"
                secure = "TRUE" if cookie.get("secure") else "FALSE"
                expiry = int(cookie.get("expires") or 0)
                rows.append("\t".join((domain, include_subdomains, path, secure, str(expiry), name, value)))
            if len(rows) == 1:
                return False
            target.write_text("\n".join(rows) + "\n", encoding="utf-8")
            return True
        finally:
            browser.close()


PROVIDERS = (
    ("SnapFrom", "https://snapfrom.com/douyin-video-downloader/", re.compile(r"^download$", re.I)),
    ("FetchPan", "https://fetchpan.com/downloaders/douyin", re.compile(r"download free", re.I)),
    ("Cunyinghe", "https://cunyinghe.com/en/douyin-video-download", re.compile(r"find files", re.I)),
    ("SaveTik", "https://savetik.io/vi/douyin-video-downloader", re.compile(r"download|tải xuống", re.I)),
    ("VideoSpilot", "https://videospilot.com/douyin-downloader", re.compile(r"download|save|parse|tải|continue", re.I)),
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
    for selector in ('input.search__input', 'input[type="url"]', 'input[type="text"]',
                     'input[type="search"]', 'input:not([type])', "textarea",
                     '[role="textbox"]', '[contenteditable="true"]'):
        item = _first_visible(page.locator(selector))
        if item is not None:
            return item
    return None


def _button(page, pattern):
    selectors = ('button', '[role="button"]', 'input[type="submit"]',
                 'input[type="button"]', 'button[type="submit"]')
    for selector in selectors:
        items = page.locator(selector)
        for i in range(min(items.count(), 100)):
            item = items.nth(i)
            try:
                if not item.is_visible() or not item.is_enabled():
                    continue
                label = " ".join(filter(None, (
                    item.inner_text(),
                    item.get_attribute("value"),
                    item.get_attribute("aria-label"),
                    item.get_attribute("title"),
                ))).strip()
                if pattern.search(label) or (selector == 'button[type="submit"]' and not label):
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


def _video_element_urls(page):
    """Return media URLs explicitly exposed by public HTML video elements."""
    try:
        values = page.locator("video, video source").evaluate_all(
            "els => els.flatMap(el => [el.currentSrc, el.src, el.getAttribute('src')]).filter(Boolean)"
        )
    except Exception:
        return []
    return list(dict.fromkeys(
        value for value in values
        if isinstance(value, str) and value.startswith(("https://", "http://"))
    ))

def _download_from_public_douyin_page(source_url: str, video_id: str, dest: Path) -> dict | None:
    """Read media exposed by a normal public Douyin page in an anonymous browser session."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            context = browser.new_context(
                locale="zh-CN",
                user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/140.0.0.0 Safari/537.36"),
                accept_downloads=True,
            )
            page = context.new_page()
            details = []

            def capture(response):
                if "aweme/v1/web/aweme/detail" not in response.url:
                    return
                try:
                    payload = response.json()
                    detail = payload.get("aweme_detail")
                    if detail:
                        details.append(detail)
                except Exception:
                    pass

            page.on("response", capture)
            page.goto(f"https://www.douyin.com/video/{video_id}",
                      wait_until="domcontentloaded", timeout=15000)
            page.wait_for_timeout(800)

            # Close a visible login prompt only; never enter credentials or bypass a gate.
            for selector in ('button[aria-label="Close"]', 'button[aria-label="关闭"]',
                             '[class*="login"] button[class*="close"]',
                             '[class*="Login"] button[class*="close"]'):
                try:
                    close = page.locator(selector).first
                    if close.is_visible() and close.is_enabled():
                        close.click(timeout=1500)
                        break
                except Exception:
                    pass

            body = (page.locator("body").inner_text() or "").casefold()
            if any(term in body for term in (
                "verify you are human", "captcha", "turnstile",
                "access denied", "unusual traffic", "内容不可见", "作品已删除"
            )):
                context.close()
                return None

            # Prefer the public page's actual HTML video element when the web-detail
            # endpoint returns no JSON in an anonymous session.
            media_urls = []
            for _ in range(12):
                media_urls = _video_element_urls(page)
                if media_urls or details:
                    break
                page.wait_for_timeout(500)

            if details:
                detail = details[-1]
                returned_id = str(detail.get("aweme_id") or detail.get("group_id") or "").strip()
                if returned_id and returned_id != video_id:
                    raise RuntimeError(f"Douyin page returned video ID {returned_id}, expected {video_id}")
                video = detail.get("video") or {}
                candidates = []
                for rate in video.get("bit_rate") or []:
                    try:
                        candidates.append((int(rate.get("bit_rate") or 0),
                                           rate.get("play_addr", {}).get("url_list") or []))
                    except Exception:
                        pass
                candidates.sort(key=lambda pair: pair[0], reverse=True)
                media_urls.extend(u for _, group in candidates for u in group)
                media_urls.extend((video.get("play_addr") or {}).get("url_list") or [])

            for media_url in dict.fromkeys(media_urls):
                try:
                    response = context.request.get(
                        media_url,
                        headers={"Referer": "https://www.douyin.com/"},
                        timeout=20000,
                    )
                    data = response.body() if response.status == 200 else b""
                    if len(data) >= 1024 and b"ftyp" in data[:128]:
                        dest.write_bytes(data)
                        context.close()
                        return {
                            "local_path": str(dest),
                            "download_method": "Douyin public guest page HTML video element/media URL",
                            "suggested_filename": f"douyin-{video_id}.mp4",
                            "savetik_used": False,
                            "public_provider": "Douyin public page",
                        }
                except Exception:
                    continue
            # Alternate public share page: some guest sessions expose the player
            # here even when the canonical www.douyin.com page is only a shell.
            details.clear()
            share_url = f"https://www.iesdouyin.com/share/video/{video_id}/?region=CN&mid={video_id}"
            try:
                page.goto(share_url, wait_until="domcontentloaded", timeout=15000)
                for _ in range(16):
                    media_urls = _video_element_urls(page)
                    if media_urls or details:
                        break
                    page.wait_for_timeout(500)
                body = (page.locator("body").inner_text() or "").casefold()
                blocked = any(term in body for term in (
                    "verify you are human", "captcha", "turnstile",
                    "access denied", "unusual traffic", "内容不可见", "作品已删除"
                ))
                if not blocked:
                    if details:
                        detail = details[-1]
                        returned_id = str(detail.get("aweme_id") or detail.get("group_id") or "").strip()
                        if returned_id and returned_id != video_id:
                            raise RuntimeError(f"Douyin share page returned ID {returned_id}, expected {video_id}")
                        video = detail.get("video") or {}
                        for rate in sorted(video.get("bit_rate") or [], key=lambda x: int(x.get("bit_rate") or 0), reverse=True):
                            media_urls.extend((rate.get("play_addr") or {}).get("url_list") or [])
                        media_urls.extend((video.get("play_addr") or {}).get("url_list") or [])
                    for media_url in dict.fromkeys(media_urls):
                        try:
                            response = context.request.get(
                                media_url, headers={"Referer": "https://www.iesdouyin.com/"}, timeout=20000
                            )
                            data = response.body() if response.status == 200 else b""
                            if len(data) >= 1024 and b"ftyp" in data[:128]:
                                dest.write_bytes(data)
                                context.close()
                                return {
                                    "local_path": str(dest),
                                    "download_method": "Douyin public iesdouyin share page guest video element/media URL",
                                    "suggested_filename": f"douyin-{video_id}.mp4",
                                    "savetik_used": False,
                                    "public_provider": "Douyin public share page",
                                }
                        except Exception:
                            continue
            except Exception:
                pass
            context.close()
            return None
        finally:
            browser.close()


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
    gates = ("verify you are human", "checking your browser", "captcha", "turnstile", "access denied", "unusual traffic", "complete the security check")

    # Prefer the source platform's own public page in an anonymous browser session.
    try:
        guest = _download_from_public_douyin_page(source_url, expected_video_id, dest)
        if guest:
            return guest
    except Exception as exc:
        failures.append(f"Douyin public page: {type(exc).__name__}: {exc}")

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
                    page.goto(url, wait_until="domcontentloaded", timeout=15000)
                    page.locator("body").wait_for(state="visible", timeout=4000)
                    page.wait_for_timeout(800)
                    body = (page.locator("body").inner_text() or "").casefold()
                    if any(g in body for g in gates):
                        failures.append(f"{name}: verification/access gate; skipped")
                        continue
                    box = _input(page)
                    if box is None:
                        failures.append(f"{name}: input not found; title={page.title()!r}; url={page.url}")
                        continue
                    box.fill(source_url)
                    # Some providers require a simple rights declaration. Do not tick it
                    # automatically; skip rather than attest to rights the operator has not confirmed.
                    text_now = (page.locator("body").inner_text() or "").casefold()
                    rights_words = ("i own this video", "i have permission", "i have the rights",
                                    "confirm you have the rights", "i am authorized")
                    if any(term in text_now for term in rights_words):
                        failures.append(f"{name}: explicit rights attestation required; skipped")
                        continue
                    submit = _button(page, submit_re)
                    if submit is None:
                        submit = _button(page, re.compile(r"download|parse|fetch|submit|continue|tải|find", re.I))
                    if submit is None:
                        failures.append(f"{name}: submit control not found; title={page.title()!r}; url={page.url}")
                        continue
                    try:
                        with page.expect_popup(timeout=1000) as popup_info:
                            submit.click(timeout=5000)
                        result_page = popup_info.value
                        result_page.wait_for_load_state("domcontentloaded", timeout=6000)
                        result_page.wait_for_timeout(1000)
                        target_page = result_page
                    except PlaywrightTimeoutError:
                        submit.click(timeout=5000) if not page.url else None
                        target_page = page
                    target_page.wait_for_timeout(2500)
                    page = target_page
                    body = (page.locator("body").inner_text() or "").casefold()
                    if any(g in body for g in gates):
                        failures.append(f"{name}: verification/access gate after submit; skipped")
                        continue

                    # Some services expose the MP4 as a public anchor rather than a browser download.
                    for href in _direct_mp4_links(page):
                        try:
                            response = context.request.get(href, timeout=12000)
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
                                with page.expect_download(timeout=4000) as info:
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
                            page.wait_for_timeout(800)
                            for href2 in _direct_mp4_links(page):
                                try:
                                    response = context.request.get(href2, timeout=12000)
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
