import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bqi_agent.source_downloader import _download_github_release_asset


class FakeResponse:
    def __init__(self, payload: bytes):
        self.payload = payload
        self.offset = 0

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        if size < 0:
            size = len(self.payload) - self.offset
        chunk = self.payload[self.offset:self.offset + size]
        self.offset += len(chunk)
        return chunk


class GitHubReleaseMediaTests(unittest.TestCase):
    def evidence(self, payload=b"licensed-video", sha=None):
        return {
            "source_url": "https://www.douyin.com/video/123456789",
            "working_title_vi": "Video nguồn đã được cấp quyền",
            "download_authorization_basis": "Written creator permission",
            "github_release_asset": {
                "tag_name": "daily-sources-20261204",
                "asset_name": "long-source.mp4",
                "sha256": sha or hashlib.sha256(payload).hexdigest(),
            },
        }

    def release_payload(self, payload=b"licensed-video"):
        return json.dumps({
            "tag_name": "daily-sources-20261204",
            "draft": False,
            "assets": [{
                "id": 987,
                "name": "long-source.mp4",
                "state": "uploaded",
                "size": len(payload),
                "browser_download_url": (
                    "https://github.com/sdfsfsdfssssf/BQI-Agent/releases/download/"
                    "daily-sources-20261204/long-source.mp4"
                ),
            }],
        }).encode()

    def test_downloads_exact_asset_and_verifies_checksum(self):
        payload = b"licensed-video"
        with tempfile.TemporaryDirectory() as tmp:
            with patch(
                "bqi_agent.source_downloader.urllib.request.urlopen",
                side_effect=[FakeResponse(self.release_payload(payload)), FakeResponse(payload)],
            ):
                result = _download_github_release_asset(self.evidence(payload), Path(tmp), 1024)
            self.assertEqual(result["download_method"], "github_release_asset")
            self.assertEqual(result["video_id"], "123456789")
            self.assertEqual(Path(result["local_path"]).read_bytes(), payload)
            self.assertEqual(result["sha256"], hashlib.sha256(payload).hexdigest())
            self.assertEqual(result["github_release"]["asset_id"], 987)

    def test_rejects_checksum_mismatch_and_removes_partial_file(self):
        payload = b"licensed-video"
        evidence = self.evidence(payload, sha="0" * 64)
        with tempfile.TemporaryDirectory() as tmp:
            with patch(
                "bqi_agent.source_downloader.urllib.request.urlopen",
                side_effect=[FakeResponse(self.release_payload(payload)), FakeResponse(payload)],
            ):
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    _download_github_release_asset(evidence, Path(tmp), 1024)
            self.assertEqual(list(Path(tmp).glob("source.*")), [])

    def test_rejects_asset_url_outside_repository(self):
        payload = b"licensed-video"
        release = json.loads(self.release_payload(payload))
        release["assets"][0]["browser_download_url"] = "https://example.com/evil.mp4"
        with tempfile.TemporaryDirectory() as tmp:
            with patch(
                "bqi_agent.source_downloader.urllib.request.urlopen",
                return_value=FakeResponse(json.dumps(release).encode()),
            ):
                with self.assertRaisesRegex(ValueError, "không khớp GitHub Release"):
                    _download_github_release_asset(self.evidence(payload), Path(tmp), 1024)

    def test_rejects_invalid_checksum_before_network(self):
        evidence = self.evidence()
        evidence["github_release_asset"]["sha256"] = "not-a-checksum"
        with patch("bqi_agent.source_downloader.urllib.request.urlopen") as fetch:
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                _download_github_release_asset(evidence, Path("unused"), 1024)
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
