import unittest
from unittest.mock import patch

from bqi_agent import research


class ResearchTests(unittest.TestCase):
    @patch("bqi_agent.research.gdelt_news_search")
    @patch("bqi_agent.research._fallback_news_rss")
    @patch("bqi_agent.research.google_news_rss")
    def test_news_discovery_falls_back_from_google_to_bing(self, google, bing, gdelt):
        google.return_value = [{"error": "Google RSS unavailable", "query": "搞笑短剧"}]
        bing.return_value = [{"title": "Bing fallback result", "url": "https://news.example/fallback",
                              "source": "Bing News RSS", "content_verified": False}]
        items, diagnostics = research.collect_with_diagnostics({
            "rss_feeds": [{"query": "搞笑短剧", "hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"}],
            "douyin_queries": [],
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
        gdelt.return_value = [{"title": "GDELT result", "url": "https://news.example/gdelt",
                               "source": "GDELT", "content_verified": False}]
        items, diagnostics = research.collect_with_diagnostics({
            "rss_feeds": [{"query": "搞笑短剧", "hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"}],
            "douyin_queries": [],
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
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit):
                return b"<rss><channel><item><title>Test</title><link>https://example.com/a</link><pubDate>today</pubDate></item></channel></rss>"
        urlopen.return_value = Response()
        items = research.google_news_rss("test", hl="zh-CN", gl="CN", ceid="CN:zh-Hans")
        self.assertEqual(len(items), 1)
        self.assertFalse(items[0]["content_verified"])
        self.assertEqual(items[0]["discovery_type"], "news_rss_metadata")
        self.assertEqual(items[0]["language"], "zh-CN")

    @patch("bqi_agent.research.douyin_public_search")
    @patch("bqi_agent.research.google_news_rss")
    def test_collect_uses_douyin_as_only_video_discovery(self, rss, douyin):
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
            "bilibili_queries": ["must be ignored"],
            "enable_legacy_bilibili_discovery": True,
            "max_items_per_platform_query": 10,
        })
        self.assertEqual([item["platform"] for item in items], ["Douyin"])
        self.assertEqual(diagnostics["providers"]["douyin"]["items"], 1)
        self.assertNotIn("bilibili", diagnostics["providers"])
        douyin.assert_called_once_with("搞笑短剧", 10)


if __name__ == "__main__":
    unittest.main()
