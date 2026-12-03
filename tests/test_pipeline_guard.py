import unittest
from unittest.mock import patch

from bqi_agent import pipeline


class PipelineSourceGuardTests(unittest.TestCase):
    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    @patch("bqi_agent.pipeline.make_scripts")
    def test_rss_only_candidate_never_gets_a_fictional_script(self, make_scripts, rank_items, collect):
        collect.return_value = [{
            "title": "中国搞笑短视频热门",
            "url": "https://news.example/item",
            "source": "Example",
            "language": "zh-CN",
            "region": "CN",
            "discovery_type": "news_rss_metadata",
        }]
        rank_items.return_value = [{
            **collect.return_value[0],
            "score": 3,
            "reasons": ["test"],
            "accepted": True,
        }]
        config = {
            "channel_name": "BQI",
            "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
            "publishing": {"enabled": True},
        }
        plan = pipeline.build_plan(config)
        self.assertEqual(len(plan["ideas"]), 1)
        self.assertFalse(plan["ideas"][0]["source_content_verified"])
        self.assertEqual(plan["ideas"][0]["scripts"], {})
        self.assertEqual(plan["verified_source_count"], 0)
        make_scripts.assert_not_called()

    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    @patch("bqi_agent.pipeline.make_scripts")
    def test_unverified_rss_is_not_counted_as_verified_even_if_flag_is_missing(self, make_scripts, rank_items, collect):
        collect.return_value = [{"title": "Trend", "url": "https://news.example/item"}]
        rank_items.return_value = [{
            **collect.return_value[0], "score": 2, "reasons": [], "accepted": True,
            "source_evidence": {
                "source_url": "https://news.example/item",
                "platform": "Google News",
                "summary": "A" * 200,
            },
        }]
        config = {
            "channel_name": "BQI",
            "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
        }
        plan = pipeline.build_plan(config)
        self.assertEqual(plan["verified_source_count"], 0)
        make_scripts.assert_not_called()


    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    @patch("bqi_agent.pipeline.make_scripts")
    def test_verified_transcript_still_cannot_trigger_unrelated_fiction(self, make_scripts, rank_items, collect):
        collect.return_value = [{"title": "Chinese short drama plot", "url": "https://news.example/item"}]
        rank_items.return_value = [{
            **collect.return_value[0], "score": 5, "reasons": ["test"], "accepted": True,
            "source_evidence": {
                "source_url": "https://video.example/source",
                "platform": "authorized source",
                "transcript": "A verified transcript with enough words to pass the minimum content length. " * 3,
                "content_verified": True,
            },
        }]
        config = {
            "channel_name": "BQI", "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
        }
        plan = pipeline.build_plan(config)
        self.assertTrue(plan["ideas"][0]["source_content_verified"])
        self.assertEqual(plan["ideas"][0]["scripts"], {})
        self.assertFalse(plan["source_led_script_engine_ready"])
        make_scripts.assert_not_called()


if __name__ == "__main__":
    unittest.main()
