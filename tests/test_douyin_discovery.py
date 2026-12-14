import unittest
from unittest.mock import patch

from bqi_agent.douyin_discovery import douyin_public_search


class DouyinDiscoveryTests(unittest.TestCase):
    @patch("bqi_agent.douyin_discovery.urllib.request.urlopen")
    def test_extracts_public_douyin_video_ids(self, urlopen):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit):
                return b'{"aweme_id":"7703599524312386866"} {"awemeId":"7704327841667730729"}'
        urlopen.return_value = Response()
        rows = douyin_public_search("搞笑短剧", 5)
        self.assertEqual([x["platform_video_id"] for x in rows], [
            "7703599524312386866", "7704327841667730729"
        ])
        self.assertTrue(all(x["platform"] == "Douyin" for x in rows))
        self.assertTrue(all(x["content_verified"] is False for x in rows))
        self.assertTrue(all(x["rights_verified"] is False for x in rows))

    @patch("bqi_agent.douyin_discovery.urllib.request.urlopen")
    def test_reports_login_wall_without_bypass(self, urlopen):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return "登录后查看更多视频".encode()
        urlopen.return_value = Response()
        rows = douyin_public_search("短剧")
        self.assertIn("require login", rows[0]["error"])

    @patch("bqi_agent.douyin_discovery.urllib.request.urlopen")
    def test_reports_page_format_change(self, urlopen):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return b"<html>empty</html>"
        urlopen.return_value = Response()
        rows = douyin_public_search("短剧")
        self.assertIn("no parseable public video IDs", rows[0]["error"])

    @patch("bqi_agent.douyin_discovery.urllib.request.urlopen")
    def test_extracts_ids_from_json_escaped_inside_html(self, urlopen):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit):
                return b'<script>window.data = "{\\\"aweme_id\\\":\\\"7712345678901234567\\\"}";</script>'
        urlopen.return_value = Response()
        rows = douyin_public_search("搞笑短剧", 5)
        self.assertEqual([x["platform_video_id"] for x in rows], ["7712345678901234567"])
        self.assertFalse(rows[0]["content_verified"])
        self.assertFalse(rows[0]["rights_verified"])

    @patch("bqi_agent.douyin_discovery.urllib.request.urlopen")
    def test_extracts_public_post_description_as_unverified_title(self, urlopen):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit):
                return '{"aweme_id":"7712345678901234567","desc":"职场反转：老板被员工说服"}'.encode()
        urlopen.return_value = Response()
        rows = douyin_public_search("搞笑短剧", 5)
        self.assertEqual(rows[0]["title"], "职场反转：老板被员工说服")
        self.assertFalse(rows[0]["content_verified"])
        self.assertFalse(rows[0]["rights_verified"])

    @patch("bqi_agent.douyin_discovery.urllib.request.urlopen")
    def test_extracts_ids_from_html_video_links_when_json_is_absent(self, urlopen):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit):
                return b'<a href="https://www.douyin.com/video/7712345678901234567">video</a>'
        urlopen.return_value = Response()
        rows = douyin_public_search("搞笑短剧", 5)
        self.assertEqual([x["platform_video_id"] for x in rows], ["7712345678901234567"])

    def test_empty_query_returns_empty(self):
        self.assertEqual(douyin_public_search(" "), [])
