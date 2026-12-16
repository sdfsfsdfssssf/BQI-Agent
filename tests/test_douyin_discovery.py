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

    @patch("bqi_agent.douyin_discovery.urllib.request.urlopen")
    def test_uses_public_search_index_fallback_and_returns_douyin_only(self, urlopen):
        class Response:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return self.payload
        urlopen.side_effect = [
            Response(b"<html>search shell without public video ids</html>"),
            Response('<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.douyin.com%2Fvideo%2F7718053249735003455">高分短剧</a>'.encode("utf-8")),
        ]
        rows = douyin_public_search("中国微短剧", 5)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["platform"], "Douyin")
        self.assertEqual(rows[0]["platform_video_id"], "7718053249735003455")
        self.assertEqual(rows[0]["url"], "https://www.douyin.com/video/7718053249735003455")
        self.assertEqual(rows[0]["title"], "高分短剧")
        self.assertFalse(rows[0]["content_verified"])
        self.assertFalse(rows[0]["rights_verified"])
        self.assertEqual(urlopen.call_count, 2)

    @patch("bqi_agent.douyin_discovery.urllib.request.urlopen")
    def test_public_search_index_rejects_non_douyin_video_hosts(self, urlopen):
        class Response:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return self.payload
        urlopen.side_effect = [
            Response(b"<html>search shell without public video ids</html>"),
            Response(b'<a class="result__a" href="https://www.bilibili.com/video/BV1234567890">not Douyin</a>'),
            Response(b'<a href="https://www.bilibili.com/video/BV1234567890">still not Douyin</a>'),
            Response(b'<rss><channel><item><title>Not Douyin</title><link>https://www.bilibili.com/video/BV1234567890</link></item></channel></rss>'),
            Response(b"<html>no direct Douyin results</html>"),
        ]
        rows = douyin_public_search("中国微短剧", 5)
        self.assertIn("no valid Douyin video URLs", rows[0]["error"])
        self.assertEqual(urlopen.call_count, 5)

    @patch("bqi_agent.douyin_discovery.urllib.request.urlopen")
    def test_google_search_index_fallback_runs_after_duckduckgo_challenge(self, urlopen):
        class Response:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return self.payload
        urlopen.side_effect = [
            Response(b"<html>Douyin search shell without public ids</html>"),
            Response(b"<html>captcha anomaly-modal</html>"),
            Response('<a href="/url?q=https%3A%2F%2Fwww.douyin.com%2Fvideo%2F7718053249735003455">Google Douyin result</a>'.encode("utf-8")),
        ]
        rows = douyin_public_search("中国微短剧", 5)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["platform"], "Douyin")
        self.assertEqual(rows[0]["platform_video_id"], "7718053249735003455")
        self.assertEqual(rows[0]["title"], "Google Douyin result")
        self.assertEqual(urlopen.call_count, 3)

    @patch("bqi_agent.douyin_discovery.urllib.request.urlopen")
    def test_bing_rss_fallback_returns_only_direct_douyin_links(self, urlopen):
        class Response:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return self.payload
        urlopen.side_effect = [
            Response(b"<html>Douyin search shell without public ids</html>"),
            Response(b"<html>captcha anomaly-modal</html>"),
            Response(b"<html>Google search page without Douyin links</html>"),
            Response(b'<rss><channel><item><title>Douyin result title</title><link>https://www.douyin.com/video/7718053249735003455</link></item></channel></rss>'),
            Response(b"<html>no direct Douyin results</html>"),
        ]
        rows = douyin_public_search("中国微短剧", 5)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["platform"], "Douyin")
        self.assertEqual(rows[0]["platform_video_id"], "7718053249735003455")
        self.assertEqual(rows[0]["title"], "Douyin result title")
        self.assertEqual(rows[0]["source"], "Bing RSS index → Douyin")
        self.assertEqual(urlopen.call_count, 4)


    @patch("bqi_agent.douyin_discovery.urllib.request.urlopen")
    def test_baidu_fallback_returns_only_official_douyin_links(self, urlopen):
        class Response:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return self.payload
        urlopen.side_effect = [
            Response(b"<html>Douyin search shell without public ids</html>"),
            Response(b"<html>captcha anomaly-modal</html>"),
            Response(b"<html>Google search page without Douyin links</html>"),
            Response(b"<rss><channel></channel></rss>"),
            Response('<a href="https://jingxuan.douyin.com/jingxuan?modal_id=7718344386820430729">AI短剧反转</a>'.encode("utf-8")),
        ]
        rows = douyin_public_search("中国微短剧", 5)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["platform"], "Douyin")
        self.assertEqual(rows[0]["platform_video_id"], "7718344386820430729")
        self.assertEqual(rows[0]["url"], "https://www.douyin.com/video/7718344386820430729")
        self.assertEqual(rows[0]["source"], "Baidu public search index → Douyin")
        self.assertFalse(rows[0]["content_verified"])
        self.assertFalse(rows[0]["rights_verified"])
        self.assertEqual(urlopen.call_count, 5)

    def test_empty_query_returns_empty(self):
        self.assertEqual(douyin_public_search(" "), [])
