import json
import unittest
from unittest.mock import patch

from bqi_agent.bilibili_subtitles import fetch_bilibili_public_subtitles


class BilibiliSubtitleTests(unittest.TestCase):
    def test_rejects_non_bilibili_video_url(self):
        for url in (
            "https://example.com/BV1rJQoB4Evx",
            "https://bilibili.com.example.org/video/BV1rJQoB4Evx",
            "http://www.bilibili.com/video/BV1rJQoB4Evx",
            "https://www.bilibili.com/not-a-video",
        ):
            with self.subTest(url=url):
                result = fetch_bilibili_public_subtitles(url)
                self.assertEqual(result["status"], "invalid_video_url")

    @patch("bqi_agent.bilibili_subtitles.urllib.request.urlopen")
    def test_http_412_is_reported_as_provider_block_without_retry(self, urlopen):
        from urllib.error import HTTPError
        urlopen.side_effect = HTTPError(
            "https://api.bilibili.com/x/web-interface/view", 412,
            "Precondition Failed", {}, None
        )
        result = fetch_bilibili_public_subtitles("https://www.bilibili.com/video/BV1rJQoB4Evx")
        self.assertEqual(result["status"], "endpoint_blocked_http_412")
        self.assertEqual(urlopen.call_count, 1)
        self.assertFalse(result["content_verified"])
        self.assertFalse(result["rights_verified"])

    @patch("bqi_agent.bilibili_subtitles.urllib.request.urlopen")
    def test_fetches_public_subtitles_without_marking_content_or_rights_verified(self, urlopen):
        class Response:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return json.dumps(self.payload).encode("utf-8")

        urlopen.side_effect = [
            Response({"code": 0, "data": {"title": "Demo", "cid": 123, "pages": [{"cid": 123}]}}),
            Response({"code": 0, "data": {"subtitle": {"subtitles": [
                {"lan": "zh-CN", "lan_doc": "中文", "subtitle_url": "//aisubtitle.hdslb.com/bfs/subtitle/test.json"}
            ]}}}),
            Response({"body": [
                {"from": 2.0, "to": 3.5, "content": "你好"},
                {"from": 0.0, "to": 1.5, "content": "大家好"},
            ]}),
        ]
        result = fetch_bilibili_public_subtitles("https://www.bilibili.com/video/BV1rJQoB4Evx")
        self.assertEqual(result["status"], "public_subtitles_retrieved")
        self.assertEqual(result["cue_count"], 2)
        self.assertEqual(result["tracks"][0]["language"], "zh-CN")
        self.assertEqual(result["tracks"][0]["cues"][0]["text"], "大家好")
        self.assertFalse(result["content_verified"])
        self.assertFalse(result["rights_verified"])
        self.assertEqual(urlopen.call_count, 3)

    @patch("bqi_agent.bilibili_subtitles.urllib.request.urlopen")
    def test_does_not_attempt_to_bypass_login_required_subtitles(self, urlopen):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit):
                return json.dumps({"code": 0, "data": {"cid": 456, "subtitle": {"subtitles": []}, "need_login_subtitle": True}}).encode("utf-8")
        urlopen.return_value = Response()
        result = fetch_bilibili_public_subtitles("https://www.bilibili.com/video/BV1rJQoB4Evx")
        self.assertEqual(result["status"], "login_required")
        self.assertEqual(urlopen.call_count, 2)
        self.assertFalse(result["content_verified"])
        self.assertFalse(result["rights_verified"])

    @patch("bqi_agent.bilibili_subtitles.urllib.request.urlopen")
    def test_rejects_untrusted_subtitle_cdn(self, urlopen):
        class Response:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return json.dumps(self.payload).encode("utf-8")
        urlopen.side_effect = [
            Response({"code": 0, "data": {"cid": 123}}),
            Response({"code": 0, "data": {"subtitle": {"subtitles": [
                {"lan": "zh-CN", "subtitle_url": "https://evil.example/steal"}
            ]}}}),
        ]
        result = fetch_bilibili_public_subtitles("https://www.bilibili.com/video/BV1rJQoB4Evx")
        self.assertEqual(result["status"], "tracks_listed_but_unavailable")
        self.assertFalse(result["rights_verified"])


if __name__ == "__main__":
    unittest.main()
