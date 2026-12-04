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
            "source_url": "https://www.bilibili.com/video/BV1xx411c7mD",
            "platform": "Bilibili",
            "download_authorized": True,
            "download_authorization_basis": "Creator permission confirmed",
            **extra,
        }

    def test_rejects_without_authorization(self):
        with self.assertRaisesRegex(ValueError, "BLOCKED"):
            _validate_evidence(self.evidence(download_authorized=False))

    def test_rejects_unsupported_host(self):
        with self.assertRaises(ValueError):
            _validate_evidence(self.evidence(source_url="https://example.com/video"))

    def test_accepts_additional_public_platform_hosts_when_authorized(self):
        for url in (
            "https://vimeo.com/123456789",
            "https://www.dailymotion.com/video/x123",
            "https://archive.org/details/example",
            "https://www.kuaishou.com/short-video/example",
        ):
            with self.subTest(url=url):
                self.assertEqual(_validate_evidence(self.evidence(source_url=url)), url)

    def test_rejects_non_https(self):
        with self.assertRaises(ValueError):
            _validate_evidence(self.evidence(source_url="http://www.bilibili.com/video/BV1xx411c7mD"))



    def test_rejects_embedded_credentials(self):
        with self.assertRaisesRegex(ValueError, "không có thông tin đăng nhập"):
            _validate_evidence(self.evidence(
                source_url="https://user:pass@www.bilibili.com/video/BV1xx411c7mD"
            ))

    def test_rejects_custom_port(self):
        with self.assertRaisesRegex(ValueError, "cổng tùy chỉnh"):
            _validate_evidence(self.evidence(
                source_url="https://www.bilibili.com:8443/video/BV1xx411c7mD"
            ))

    def test_rejects_url_fragment(self):
        with self.assertRaisesRegex(ValueError, "fragment"):
            _validate_evidence(self.evidence(
                source_url="https://www.bilibili.com/video/BV1xx411c7mD#private"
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
                    return {"id": "BV123", "title": "Test", "uploader": "Creator", "duration": 42}
                def prepare_filename(self, info):
                    return str(Path(tmp, "source.webm"))
            fake_module = types.SimpleNamespace(YoutubeDL=FakeYDL)
            with patch.dict(sys.modules, {"yt_dlp": fake_module}):
                result = download_source_video(self.evidence(), tmp)
            self.assertEqual(result["status"], "downloaded")
            self.assertEqual(Path(result["local_path"]).read_bytes(), b"fake-video")
            self.assertTrue(Path(tmp, "source-video-metadata.json").is_file())


if __name__ == "__main__":
    unittest.main()
