import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.fetch_source_evidence_feed import fetch_feed, ALLOWED_FEED_HOSTS


def valid_package():
    def source(url):
        return {
            "source_url": url,
            "platform": "Douyin",
            "footage_type": "live_action",
            "creator_ai_label": "not_ai_generated",
            "human_visual_reviewed": True,
            "working_title_vi": "Câu chuyện giải trí bất ngờ",
            "content_verified": True,
            "verification_method": "Đối chiếu video gốc và phụ đề",
            "download_authorized": True,
            "download_authorization_basis": "Video do BQI sở hữu và cấp quyền",
            "translation_metadata": {"status": "human_reviewed"},
            "segments": [
                {"source_text": f"source {i}", "vietnamese_translation": f"dịch {i}",
                 "visual_description": f"cảnh {i}", "speaker": "Người dẫn"}
                for i in range(6)
            ],
        }
    return {
        "matched_trend_title": "Một video giải trí mới đã được xác minh",
        "long_video_source": source("https://www.douyin.com/video/1234567890"),
        "short_video_source": source("https://www.douyin.com/video/9876543210"),
    }

class SourceEvidenceFeedTests(unittest.TestCase):
    def test_only_explicit_raw_hosts_are_allowed(self):
        self.assertEqual(ALLOWED_FEED_HOSTS, {
            "raw.githubusercontent.com", "gist.githubusercontent.com", "gitlab.com"
        })

    def test_rejects_untrusted_host(self):
        with self.assertRaises(ValueError):
            fetch_feed("https://example.com/evidence.json")

    def test_rejects_http(self):
        with self.assertRaises(ValueError):
            fetch_feed("http://raw.githubusercontent.com/owner/repo/main/feed.json")

    def test_rejects_custom_port(self):
        with self.assertRaises(ValueError):
            fetch_feed("https://raw.githubusercontent.com:8443/owner/repo/main/feed.json")

    def test_rejects_url_credentials(self):
        with self.assertRaises(ValueError):
            fetch_feed("https://user:pass@raw.githubusercontent.com/owner/repo/main/feed.json")

    @patch("scripts.fetch_source_evidence_feed.urllib.request.build_opener")
    def test_accepts_valid_json_evidence_feed(self, build_opener):
        payload = json.dumps(valid_package()).encode("utf-8")

        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def geturl(self): return "https://raw.githubusercontent.com/owner/repo/main/feed.json"
            def read(self, _limit): return payload

        class Opener:
            def open(self, request, timeout): return Response()

        build_opener.return_value = Opener()
        result = fetch_feed("https://raw.githubusercontent.com/owner/repo/main/feed.json")
        self.assertEqual(result["long_video_source"]["platform"], "Douyin")
        self.assertNotEqual(result["long_video_source"]["source_url"], result["short_video_source"]["source_url"])

    @patch("scripts.fetch_source_evidence_feed.urllib.request.build_opener")
    def test_rejects_invalid_evidence_even_if_json_is_valid(self, build_opener):
        payload = json.dumps([{"source_url": "https://youtu.be/abc"}]).encode("utf-8")

        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def geturl(self): return "https://raw.githubusercontent.com/owner/repo/main/feed.json"
            def read(self, _limit): return payload

        class Opener:
            def open(self, request, timeout): return Response()

        build_opener.return_value = Opener()
        with self.assertRaises(ValueError):
            fetch_feed("https://raw.githubusercontent.com/owner/repo/main/feed.json")


if __name__ == "__main__":
    unittest.main()
