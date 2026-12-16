import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from bqi_agent.source_downloader import _validate_evidence, download_source_video


class SourceDownloaderTests(unittest.TestCase):
    def evidence(self, **extra):
        return {
            "source_url": "https://www.douyin.com/video/123456789",
            "platform": "Douyin",
            "download_authorized": True,
            "download_authorization_basis": "Creator permission confirmed",
            **extra,
        }

    def test_rejects_without_authorization(self):
        with self.assertRaisesRegex(ValueError, "BLOCKED"):
            _validate_evidence(self.evidence(download_authorized=False))

    def test_rejects_non_douyin_platform_labels(self):
        evidence = self.evidence(platform="Wikimedia Commons")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "chỉ chấp nhận video có nguồn Douyin"):
                download_source_video(evidence, tmp)

    def test_rejects_non_douyin_hosts(self):
        for url in (
            "https://www.bilibili.com/video/BV1xx411c7mD",
            "https://www.youtube.com/watch?v=example",
            "https://www.kuaishou.com/short-video/example",
            "https://example.com/video",
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    _validate_evidence(self.evidence(source_url=url))

    def test_rejects_mismatched_modal_id_in_source_evidence(self):
        evidence = self.evidence(
            source_url="https://www.douyin.com/jingxuan?modal_id=123456789",
            source_video_id="987654321",
        )
        with self.assertRaisesRegex(ValueError, "không khớp URL"):
            _validate_evidence(evidence)

    def test_accepts_matching_modal_id_in_source_evidence(self):
        evidence = self.evidence(
            source_url="https://www.douyin.com/jingxuan?modal_id=123456789",
            source_video_id="123456789",
        )
        self.assertEqual(_validate_evidence(evidence), evidence["source_url"])

    def test_accepts_douyin_public_hosts_when_authorized(self):
        for url in (
            "https://www.douyin.com/video/123456789",
            "https://v.douyin.com/AbCdEf/",
            "https://douyin.com/video/123456789",
        ):
            with self.subTest(url=url):
                self.assertEqual(_validate_evidence(self.evidence(source_url=url)), url)

    def test_rejects_non_https(self):
        with self.assertRaises(ValueError):
            _validate_evidence(self.evidence(source_url="http://www.douyin.com/video/123456789"))

    def test_rejects_embedded_credentials(self):
        with self.assertRaisesRegex(ValueError, "không có thông tin đăng nhập"):
            _validate_evidence(self.evidence(
                source_url="https://user:pass@www.douyin.com/video/123456789"
            ))

    def test_rejects_custom_port(self):
        with self.assertRaisesRegex(ValueError, "cổng tùy chỉnh"):
            _validate_evidence(self.evidence(
                source_url="https://www.douyin.com:8443/video/123456789"
            ))

    def test_rejects_url_fragment(self):
        with self.assertRaisesRegex(ValueError, "fragment"):
            _validate_evidence(self.evidence(
                source_url="https://www.douyin.com/video/123456789#private"
            ))

    def test_rejects_malformed_url(self):
        with self.assertRaises(ValueError):
            _validate_evidence(self.evidence(source_url="https://[invalid"))

    def test_failed_extractor_does_not_reuse_stale_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            stale = Path(tmp, "source.mp4")
            stale.write_bytes(b"yesterday")
            class BrokenYDL:
                def __init__(self, options): pass
                def __enter__(self): return self
                def __exit__(self, *args): return False
                def extract_info(self, url, download=True):
                    raise RuntimeError("extractor unavailable")
            fake_module = types.SimpleNamespace(YoutubeDL=BrokenYDL)
            with patch.dict(sys.modules, {"yt_dlp": fake_module}):
                with self.assertRaisesRegex(RuntimeError, "extractor unavailable"):
                    download_source_video(self.evidence(), tmp)
            self.assertFalse(stale.exists())

    def test_downloads_and_writes_metadata_using_extractor(self):
        with tempfile.TemporaryDirectory() as tmp:
            class FakeYDL:
                def __init__(self, options):
                    self.options = options
                def __enter__(self):
                    return self
                def __exit__(self, *args):
                    return False
                def extract_info(self, url, download=True):
                    Path(tmp, "source.mp4").write_bytes(b"fake-video")
                    return {"id": "123456789", "title": "Test", "uploader": "Creator", "duration": 42}
                def prepare_filename(self, info):
                    return str(Path(tmp, "source.webm"))
            fake_module = types.SimpleNamespace(YoutubeDL=FakeYDL)
            with patch.dict(sys.modules, {"yt_dlp": fake_module}):
                result = download_source_video(self.evidence(), tmp)
            self.assertEqual(result["status"], "downloaded")
            self.assertEqual(result["platform"], "Douyin")
            self.assertFalse(result["savetik_used"])
            self.assertEqual(Path(result["local_path"]).read_bytes(), b"fake-video")
            self.assertTrue(Path(tmp, "source-video-metadata.json").is_file())



    def test_rejects_mismatched_douyin_video_id_and_removes_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            class WrongVideoYDL:
                def __init__(self, options): pass
                def __enter__(self): return self
                def __exit__(self, *args): return False
                def extract_info(self, url, download=True):
                    Path(tmp, "source.mp4").write_bytes(b"wrong-video")
                    return {"id": "987654321", "title": "Wrong", "extractor_key": "Douyin"}
                def prepare_filename(self, info):
                    return str(Path(tmp, "source.webm"))
            fake_module = types.SimpleNamespace(YoutubeDL=WrongVideoYDL)
            with patch.dict(sys.modules, {"yt_dlp": fake_module}):
                with self.assertRaisesRegex(RuntimeError, "không khớp ID nguồn"):
                    download_source_video(self.evidence(source_video_id="123456789"), tmp)
            self.assertFalse(Path(tmp, "source.mp4").exists())


    def test_uses_savetik_public_ui_after_douyin_http_403(self):
        with tempfile.TemporaryDirectory() as tmp:
            class ForbiddenYDL:
                def __init__(self, options): pass
                def __enter__(self): return self
                def __exit__(self, *args): return False
                def extract_info(self, url, download=True):
                    raise RuntimeError("HTTP Error 403: Forbidden")
            fake_module = types.SimpleNamespace(YoutubeDL=ForbiddenYDL)
            fallback_file = Path(tmp, "source.mp4")
            def fake_fallback(url, video_id, output_path):
                Path(output_path).write_bytes(b"fake-mp4-from-ui")
                return {
                    "local_path": str(output_path),
                    "download_method": "Savetik public website UI via Playwright browser download",
                    "savetik_used": True,
                }
            with patch.dict(sys.modules, {"yt_dlp": fake_module}), \
                 patch("bqi_agent.savetik_ui_downloader.download_via_savetik_ui", side_effect=fake_fallback) as fallback:
                result = download_source_video(
                    self.evidence(source_video_id="123456789"), tmp
                )
            fallback.assert_called_once()
            self.assertTrue(fallback_file.is_file())
            self.assertTrue(result["savetik_used"])
            self.assertIn("Savetik public website UI", result["download_method"])
            self.assertEqual(result["video_id"], "123456789")

    def test_uses_free_social_media_toolkit_public_douyin_adapter_after_403(self):
        with tempfile.TemporaryDirectory() as tmp:
            class ForbiddenYDL:
                def __init__(self, options): pass
                def __enter__(self): return self
                def __exit__(self, *args): return False
                def extract_info(self, url, download=True):
                    raise RuntimeError("HTTP Error 403: Forbidden")
            output = Path(tmp, "socialkit", "douyin-123456789-video.mp4")
            class FakeSocialMediaToolkit:
                def download(self, url, output_dir, include):
                    Path(output_dir).mkdir(parents=True, exist_ok=True)
                    output.write_bytes(b"socialkit-public-mp4")
                    return {
                        "status": "success", "platform": "douyin", "post_id": "123456789",
                        "items": [{"kind": "video", "local_path": str(output), "bytes": output.stat().st_size}],
                        "errors": [],
                    }
            fake_yt = types.SimpleNamespace(YoutubeDL=ForbiddenYDL)
            fake_socialkit = types.SimpleNamespace(SocialMediaToolkit=FakeSocialMediaToolkit)
            with patch.dict(sys.modules, {"yt_dlp": fake_yt, "social_media_toolkit": fake_socialkit}), patch("bqi_agent.savetik_ui_downloader.download_via_savetik_ui") as public_ui:
                result = download_source_video(self.evidence(source_video_id="123456789"), tmp)
            public_ui.assert_not_called()
            self.assertEqual(Path(result["local_path"]).read_bytes(), b"socialkit-public-mp4")
            self.assertEqual(result["video_id"], "123456789")
            self.assertIn("social-media-toolkit v0.4.1", result["download_method"])

    def test_allows_internal_review_only_without_claiming_reuse_rights(self):
        evidence = {
            "source_url": "https://www.douyin.com/video/123456789",
            "platform": "Douyin",
            "download_authorized": False,
            "internal_review_only": True,
            "download_authorization_basis": "operator-instructed internal review only; creator reuse rights unverified; no publication",
        }
        self.assertEqual(_validate_evidence(evidence), evidence["source_url"])


    def test_retries_403_with_fresh_anonymous_guest_cookies_before_public_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls = []
            class GuestRetryYDL:
                def __init__(self, options):
                    self.options = options
                    calls.append(options)
                def __enter__(self):
                    return self
                def __exit__(self, *args):
                    return False
                def extract_info(self, url, download=True):
                    if len(calls) == 1:
                        raise RuntimeError("HTTP Error 403: Fresh cookies are needed")
                    Path(tmp, "source.mp4").write_bytes(b"guest-cookie-mp4")
                    return {
                        "id": "123456789",
                        "title": "Guest retry",
                        "extractor_key": "Douyin",
                        "uploader": "Creator",
                        "duration": 30,
                    }
                def prepare_filename(self, info):
                    return str(Path(tmp, "source.webm"))
            fake_module = types.SimpleNamespace(YoutubeDL=GuestRetryYDL)
            def fake_guest_cookie_export(url, cookie_file):
                Path(cookie_file).write_text("# anonymous guest cookies\\n", encoding="utf-8")
                return True
            with patch.dict(sys.modules, {"yt_dlp": fake_module}), \
                 patch("bqi_agent.savetik_ui_downloader.export_anonymous_douyin_cookies",
                       side_effect=fake_guest_cookie_export) as guest_export, \
                 patch("bqi_agent.savetik_ui_downloader.download_via_savetik_ui") as public_ui, \
                 patch.dict(sys.modules, {"social_media_toolkit": types.SimpleNamespace(
                     SocialMediaToolkit=lambda: (_ for _ in ()).throw(AssertionError("must not reach public adapter"))
                 )}):
                result = download_source_video(self.evidence(source_video_id="123456789"), tmp)
            guest_export.assert_called_once()
            self.assertEqual(len(calls), 2)
            self.assertTrue(calls[1].get("cookiefile", "").endswith(".douyin-guest-cookies.txt"))
            self.assertEqual(calls[1]["http_headers"]["User-Agent"], calls[0]["http_headers"]["User-Agent"])
            self.assertFalse(Path(tmp, ".douyin-guest-cookies.txt").exists())
            public_ui.assert_not_called()
            self.assertEqual(result["video_id"], "123456789")
            self.assertIn("anonymous guest cookies", result["download_method"])
            self.assertEqual(Path(result["local_path"]).read_bytes(), b"guest-cookie-mp4")


class PublicDouyinVideoElementTests(unittest.TestCase):
    def test_extracts_direct_urls_from_public_video_elements(self):
        from bqi_agent.savetik_ui_downloader import _video_element_urls

        class Locator:
            def evaluate_all(self, script):
                return [
                    "https://media.example/video.mp4?token=public",
                    "blob:https://www.douyin.com/temporary",
                    "",
                    "https://media.example/video.mp4?token=public",
                ]

        class Page:
            def locator(self, selector):
                self.selector = selector
                return Locator()

        page = Page()
        urls = _video_element_urls(page)
        self.assertEqual(page.selector, "video, video source")
        self.assertEqual(urls, ["https://media.example/video.mp4?token=public"])

    def test_returns_empty_when_page_has_no_public_video_element(self):
        from bqi_agent.savetik_ui_downloader import _video_element_urls

        class Locator:
            def evaluate_all(self, script):
                raise RuntimeError("no DOM access")

        class Page:
            def locator(self, selector):
                return Locator()

        self.assertEqual(_video_element_urls(Page()), [])


class AnonymousDouyinCookieExportTests(unittest.TestCase):
    def test_writes_real_netscape_cookie_file_with_tabs_and_newlines(self):
        class FakePage:
            def goto(self, *args, **kwargs):
                return None
            def wait_for_timeout(self, milliseconds):
                return None
            def locator(self, selector):
                class Body:
                    def inner_text(self, **kwargs):
                        return "Public video page"
                return Body()

        class FakeContext:
            def new_page(self):
                return FakePage()
            def cookies(self, urls):
                return [{
                    "domain": ".douyin.com", "name": "guest_token",
                    "value": "public-value", "path": "/", "secure": True,
                    "expires": 0,
                }]

        class FakeBrowser:
            def new_context(self, **kwargs):
                return FakeContext()
            def close(self):
                return None

        class FakeChromium:
            def launch(self, **kwargs):
                return FakeBrowser()

        class FakePlaywrightManager:
            chromium = FakeChromium()
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        fake_sync_api = types.ModuleType("playwright.sync_api")
        fake_sync_api.sync_playwright = lambda: FakePlaywrightManager()
        fake_playwright = types.ModuleType("playwright")
        fake_playwright.sync_api = fake_sync_api

        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            sys.modules,
            {"playwright": fake_playwright, "playwright.sync_api": fake_sync_api},
        ):
            from bqi_agent.savetik_ui_downloader import export_anonymous_douyin_cookies
            target = Path(tmp) / "guest-cookies.txt"
            self.assertTrue(export_anonymous_douyin_cookies(
                "https://www.douyin.com/video/123456789", target
            ))
            raw = target.read_text(encoding="utf-8")
            lines = raw.splitlines()
            self.assertEqual(lines[0], "# Netscape HTTP Cookie File")
            self.assertEqual(len(lines), 2)
            fields = lines[1].split("\t")
            self.assertEqual(fields, [
                ".douyin.com", "TRUE", "/", "TRUE", "0", "guest_token", "public-value"
            ])

