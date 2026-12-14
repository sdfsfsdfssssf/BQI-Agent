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

    def test_uses_owner_supplied_media_before_extractor(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path.cwd()
            supplied_dir = workspace / "input" / "source_media"
            supplied_dir.mkdir(parents=True, exist_ok=True)
            supplied = supplied_dir / "123456789.mp4"
            supplied.write_bytes(b"owner-supplied-video")
            try:
                evidence = self.evidence(provided_media_path="input/source_media/123456789.mp4")
                with patch.dict(sys.modules, {"yt_dlp": None}):
                    result = download_source_video(evidence, Path(tmp) / "out")
                self.assertEqual(result["download_method"], "owner_supplied_media_file")
                self.assertEqual(result["video_id"], "123456789")
                self.assertEqual(Path(result["local_path"]).read_bytes(), b"owner-supplied-video")
                self.assertEqual(len(result["sha256"]), 64)
            finally:
                supplied.unlink(missing_ok=True)
                try:
                    supplied_dir.rmdir()
                    supplied_dir.parent.rmdir()
                except OSError:
                    pass

    def test_rejects_owner_supplied_path_outside_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "đường dẫn tương đối"):
                download_source_video(
                    self.evidence(provided_media_path=tmp + "/outside.mp4"),
                    Path(tmp) / "out",
                )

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


