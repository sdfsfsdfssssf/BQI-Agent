import json
import unittest
from unittest.mock import patch

from bqi_agent import research


class ResearchTests(unittest.TestCase):

    @patch("bqi_agent.research.gdelt_news_search")
    @patch("bqi_agent.research._fallback_news_rss")
    @patch("bqi_agent.research.google_news_rss")
    @patch("bqi_agent.research.bilibili_search")
    def test_news_discovery_falls_back_from_google_to_bing(self, bili, google, bing, gdelt):
        google.return_value = [{"error": "Google RSS unavailable", "query": "搞笑短剧"}]
        bing.return_value = [{"title": "Bing fallback result", "url": "https://news.example/fallback", "source": "Bing News RSS", "content_verified": False}]
        bili.return_value = []
        items, diagnostics = research.collect_with_diagnostics({
            "rss_feeds": [{"query": "搞笑短剧", "hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"}],
            "bilibili_queries": [],
        })
        self.assertEqual([item["title"] for item in items], ["Bing fallback result"])
        self.assertEqual(diagnostics["providers"]["bing_news_rss"]["items"], 1)
        gdelt.assert_not_called()

    @patch("bqi_agent.research.gdelt_news_search")
    @patch("bqi_agent.research._fallback_news_rss")
    @patch("bqi_agent.research.google_news_rss")
    def test_news_discovery_falls_back_to_gdelt(self, google, bing, gdelt):
        google.return_value = [{"error": "Google down"}]
        bing.return_value = [{"error": "Bing down"}]
        gdelt.return_value = [{"title": "GDELT result", "url": "https://news.example/gdelt", "source": "GDELT", "content_verified": False}]
        items, diagnostics = research.collect_with_diagnostics({
            "rss_feeds": [{"query": "搞笑短剧", "hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"}],
            "bilibili_queries": [],
        })
        self.assertEqual([item["title"] for item in items], ["GDELT result"])
        self.assertEqual(diagnostics["providers"]["gdelt"]["items"], 1)

    @patch("bqi_agent.research.google_news_rss")
    def test_collect_uses_each_feed_locale_and_deduplicates_urls(self, rss):
        rss.side_effect = [
            [{"title": "中国搞笑短视频", "url": "https://example.cn/a", "content_verified": False}],
            [{"title": "Duplicate", "url": "https://example.cn/a", "content_verified": False}],
            [{"title": "Vietnam comedy", "url": "https://example.vn/b", "content_verified": False}],
        ]
        feeds = [
            {"query": "抖音 搞笑", "hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"},
            {"query": "快手 短剧", "hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"},
            {"query": "phim hài", "hl": "vi", "gl": "VN", "ceid": "VN:vi"},
        ]
        result = research.collect({"rss_feeds": feeds, "max_items_per_feed": 10})
        self.assertEqual([x["url"] for x in result], ["https://example.cn/a", "https://example.vn/b"])
        self.assertEqual(rss.call_args_list[0].kwargs["hl"], "zh-CN")
        self.assertEqual(rss.call_args_list[2].kwargs["ceid"], "VN:vi")

    @patch("bqi_agent.research.urllib.request.urlopen")
    def test_rss_metadata_never_claims_source_content_verified(self, urlopen):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, _limit):
                return b"""<rss><channel><item><title>Test</title><link>https://example.com/a</link><pubDate>today</pubDate></item></channel></rss>"""
        urlopen.return_value = Response()
        items = research.google_news_rss("test", hl="zh-CN", gl="CN", ceid="CN:zh-Hans")
        self.assertEqual(len(items), 1)
        self.assertFalse(items[0]["content_verified"])
        self.assertEqual(items[0]["discovery_type"], "news_rss_metadata")
        self.assertEqual(items[0]["language"], "zh-CN")

    @patch("bqi_agent.research.urllib.request.urlopen")
    def test_bilibili_search_returns_metadata_only_and_strips_markup(self, urlopen):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, _limit):
                return json.dumps({
                    "code": 0,
                    "data": {"result": [{
                        "bvid": "BV1test",
                        "title": '<em class="keyword">搞笑短剧</em> 反转',
                        "arcurl": "https://www.bilibili.com/video/BV1test",
                        "author": "Creator",
                        "play": 12345,
                        "duration": "02:10",
                        "pubdate": 1764700000,
                    }]},
                }).encode("utf-8")
        urlopen.return_value = Response()
        items = research.bilibili_search("搞笑短剧", limit=5)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "搞笑短剧 反转")
        self.assertEqual(items[0]["platform"], "Bilibili")
        self.assertFalse(items[0]["content_verified"])
        self.assertFalse(items[0]["rights_verified"])
        self.assertEqual(items[0]["views"], 12345)

    @patch("bqi_agent.research.bilibili_search")
    @patch("bqi_agent.research.google_news_rss")
    def test_collect_merges_bilibili_results_without_duplicate_urls(self, rss, bili):
        rss.return_value = [{"title": "News result", "url": "https://www.bilibili.com/video/BV1x"}]
        bili.return_value = [
            {"title": "Duplicate", "url": "https://www.bilibili.com/video/BV1x"},
            {"title": "New Bilibili", "url": "https://www.bilibili.com/video/BV2y"},
        ]
        config = {
            "rss_feeds": [{"query": "搞笑", "hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"}],
            "bilibili_queries": ["搞笑短剧"],
            "enable_legacy_bilibili_discovery": True,
        }
        items = research.collect(config)
        self.assertEqual([item["title"] for item in items], ["News result", "New Bilibili"])
        bili.assert_called_once_with("搞笑短剧", 10)

    @patch("bqi_agent.research.bilibili_search")
    @patch("bqi_agent.research.google_news_rss")
    def test_collect_with_diagnostics_reports_empty_bilibili_queries(self, rss, bili):
        rss.return_value = [{"title": "News", "url": "https://example.com/news"}]
        bili.return_value = []
        items, diagnostics = research.collect_with_diagnostics({
            "rss_feeds": [{"query": "搞笑", "hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"}],
            "bilibili_queries": ["搞笑短剧", "反转剧情"],
            "enable_legacy_bilibili_discovery": True,
        })
        self.assertEqual(len(items), 1)
        self.assertEqual(diagnostics["providers"]["google_news_rss"]["items"], 1)
        self.assertEqual(diagnostics["providers"]["bilibili"]["queries"], 2)
        self.assertEqual(diagnostics["providers"]["bilibili"]["items"], 0)
        self.assertEqual(len(diagnostics["empty_queries"]), 2)

    @patch("bqi_agent.research.bilibili_search")
    @patch("bqi_agent.research.google_news_rss")
    def test_collect_with_diagnostics_surfaces_provider_errors(self, rss, bili):
        rss.return_value = []
        bili.return_value = [{"error": "Bilibili search failed: HTTPError"}]
        _items, diagnostics = research.collect_with_diagnostics({
            "rss_feeds": [],
            "bilibili_queries": ["搞笑短剧"],
            "enable_legacy_bilibili_discovery": True,
        })
        self.assertEqual(len(diagnostics["errors"]), 1)
        self.assertEqual(diagnostics["errors"][0]["provider"], "bilibili")

    @patch("bqi_agent.research.urllib.request.urlopen")
    def test_bilibili_search_falls_back_to_all_search_on_http_412(self, urlopen):
        from urllib.error import HTTPError
        class Response:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return json.dumps(self.payload).encode("utf-8")
        fallback_payload = {
            "code": 0,
            "data": {"result": [
                {"result_type": "bili_user", "data": []},
                {"result_type": "video", "data": [{
                    "bvid": "BV1fallback", "title": "<em>反转剧情</em> 爆笑",
                    "arcurl": "http://www.bilibili.com/video/av123",
                    "author": "Creator", "play": 9000, "duration": "01:30",
                    "pubdate": 1764700000, "description": "简介",
                }]},
            ]},
        }
        urlopen.side_effect = [
            HTTPError("https://api.bilibili.com/x/web-interface/search/type", 412, "Precondition Failed", {}, None),
            Response(fallback_payload),
        ]
        items = research.bilibili_search("反转剧情", limit=5)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "反转剧情 爆笑")
        self.assertEqual(items[0]["url"], "https://www.bilibili.com/video/BV1fallback")
        self.assertEqual(items[0]["views"], 9000)
        self.assertIn("/search/all/v2", items[0]["discovery_endpoint"])
        self.assertFalse(items[0]["content_verified"])
        self.assertFalse(items[0]["rights_verified"])
        self.assertEqual(urlopen.call_count, 2)

    @patch("bqi_agent.research.urllib.request.urlopen")
    def test_bilibili_search_does_not_retry_or_fallback_for_other_http_errors(self, urlopen):
        from urllib.error import HTTPError
        urlopen.side_effect = HTTPError("https://api.bilibili.com", 429, "Too Many Requests", {}, None)
        result = research.bilibili_search("搞笑短剧")
        self.assertEqual(len(result), 1)
        self.assertIn("HTTP 429", result[0]["error"])
        self.assertEqual(urlopen.call_count, 1)


    @patch("bqi_agent.research.douyin_public_search")
    @patch("bqi_agent.research.google_news_rss")
    def test_collect_uses_douyin_as_default_video_discovery(self, rss, douyin):
        rss.return_value = []
        douyin.return_value = [{
            "title": "Douyin video 7703599524312386866",
            "url": "https://www.douyin.com/video/7703599524312386866",
            "platform": "Douyin",
            "platform_video_id": "7703599524312386866",
            "content_verified": False,
            "rights_verified": False,
        }]
        items, diagnostics = research.collect_with_diagnostics({
            "rss_feeds": [],
            "douyin_queries": ["搞笑短剧"],
            "max_items_per_platform_query": 10,
        })
        self.assertEqual(items[0]["platform"], "Douyin")
        self.assertEqual(diagnostics["providers"]["douyin"]["queries"], 1)
        self.assertEqual(diagnostics["providers"]["douyin"]["items"], 1)
        douyin.assert_called_once_with("搞笑短剧", 10)

    @patch("bqi_agent.research.bilibili_search")
    @patch("bqi_agent.research.google_news_rss")
    def test_legacy_bilibili_is_disabled_without_explicit_opt_in(self, rss, bili):
        rss.return_value = []
        research.collect_with_diagnostics({
            "rss_feeds": [],
            "bilibili_queries": ["should not run"],
        })
        bili.assert_not_called()


if __name__ == "__main__":
    unittest.main()
