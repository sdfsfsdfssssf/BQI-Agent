from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

DOUYIN_HOSTS = {"douyin.com", "www.douyin.com", "v.douyin.com"}


def download_via_savetik_ui(source_url: str, expected_video_id: str, output_path: str | Path) -> dict:
    """Use Savetik's ordinary public web form and browser download UI.

    This intentionally does not call undocumented endpoints, reuse cookies,
    solve CAPTCHAs, or bypass sign-in/anti-bot/access restrictions.
    """
    parsed = urlsplit(source_url)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in DOUYIN_HOSTS:
        raise ValueError("Savetik fallback only accepts public HTTPS Douyin URLs.")
    if not re.fullmatch(r"\d{8,30}", str(expected_video_id or "")):
        raise ValueError("A numeric Douyin video ID is required for fallback verification.")

    try:
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Savetik UI fallback requires Playwright in requirements-intake.txt.") from exc

    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.unlink(missing_ok=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()
        try:
            page.goto(
                "https://savetik.io/vi/douyin-video-downloader",
                wait_until="domcontentloaded",
                timeout=60000,
            )
            page.locator("body").wait_for(state="visible", timeout=15000)

            # Savetik's live Vietnamese page uses input.search__input.
            input_box = page.locator("input.search__input").first
            if input_box.count() == 0 or not input_box.is_visible() or not input_box.is_enabled():
                candidates = page.locator('input[type="url"], input[type="text"]')
                input_box = None
                for index in range(min(candidates.count(), 12)):
                    candidate = candidates.nth(index)
                    if candidate.is_visible() and candidate.is_enabled():
                        input_box = candidate
                        break
                if input_box is None:
                    raise RuntimeError("Savetik public form input was not found.")
            input_box.fill(source_url)

            # The current page renders the main form action as .btn-red.
            submit = page.locator("button.btn-red").first
            if submit.count() == 0 or not submit.is_visible() or not submit.is_enabled():
                submit_candidates = page.get_by_role("button", name=re.compile(r"tải xuống|download", re.I))
                submit = None
                for index in range(min(submit_candidates.count(), 20)):
                    candidate = submit_candidates.nth(index)
                    if candidate.is_visible() and candidate.is_enabled():
                        submit = candidate
                        break
                if submit is None:
                    raise RuntimeError("Savetik's normal Download form button was not found.")
            submit.click()
            page.wait_for_timeout(5000)

            # Select only a clearly labelled MP4 or [1] result option.
            option_patterns = [
                re.compile(r"\bmp4\b.*(?:\[1\])?|(?:\[1\]).*\bmp4\b", re.I),
                re.compile(r"^\s*\[1\]\s*$", re.I),
            ]
            download_target = None
            for pattern in option_patterns:
                options = page.get_by_role("button", name=pattern)
                for index in range(min(options.count(), 20)):
                    candidate = options.nth(index)
                    if not candidate.is_visible() or not candidate.is_enabled():
                        continue
                    label = (candidate.inner_text() or "").strip().casefold()
                    if "mp3" in label or "audio" in label:
                        continue
                    download_target = candidate
                    break
                if download_target is not None:
                    break

            if download_target is None:
                links = page.locator("a[href]")
                for index in range(min(links.count(), 40)):
                    candidate = links.nth(index)
                    if not candidate.is_visible():
                        continue
                    href = candidate.get_attribute("href") or ""
                    label = (candidate.inner_text() or "").strip().casefold()
                    if "mp3" not in label and "audio" not in label and (
                        "download" in label or "mp4" in label or "hd" in label or "snapcdn" in href
                    ):
                        download_target = candidate
                        break

            if download_target is None:
                raise RuntimeError(
                    "Savetik did not expose a recognizable video-quality option (HD, Full HD, or MP4). "
                    "The workflow stopped without attempting to bypass a block."
                )

            try:
                with page.expect_download(timeout=45000) as download_info:
                    download_target.click()
                download = download_info.value
            except PlaywrightTimeoutError as exc:
                raise RuntimeError(
                    "Savetik's video option did not produce a browser download. "
                    "No hidden endpoint or access-control workaround was attempted."
                ) from exc

            suggested = download.suggested_filename or ""
            if expected_video_id not in suggested:
                raise RuntimeError(
                    f"Downloaded filename does not contain the expected Douyin ID "
                    f"{expected_video_id}; rejected filename: {suggested!r}"
                )
            download.save_as(str(destination))
        finally:
            context.close()
            browser.close()

    if not destination.is_file() or destination.stat().st_size < 1024:
        destination.unlink(missing_ok=True)
        raise RuntimeError("Savetik browser download is missing or too small to be a valid video.")
    with destination.open("rb") as stream:
        header = stream.read(64)
    if b"ftyp" not in header:
        destination.unlink(missing_ok=True)
        raise RuntimeError("Savetik download is not recognized as an MP4 container; file rejected.")

    return {
        "local_path": str(destination),
        "download_method": "Savetik public website UI via Playwright browser download",
        "suggested_filename": suggested,
        "savetik_used": True,
    }
