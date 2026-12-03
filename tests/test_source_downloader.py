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

    def test_rejects_non_https(self):
        with self.assertRaises(ValueError):
            _validate_evidence(self.evidence(source_url="http://www.bilibili.com/video/BV1xx411c7mD"))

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
