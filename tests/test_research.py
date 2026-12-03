import unittest
from unittest.mock import patch

from bqi_agent import research


class ResearchTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
