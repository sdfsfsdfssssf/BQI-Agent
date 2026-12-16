import unittest

from scripts.refresh_douyin_review_targets import build_targets


class RefreshDouyinReviewTargetsTests(unittest.TestCase):
    def setUp(self):
        self.config = {"douyin_queries": ["搞笑短剧", "中国微短剧"], "max_items_per_platform_query": 10}
        self.seed = {
            "candidates": [
                {"source_url": "https://www.douyin.com/video/1111111111", "source_video_id": "1111111111", "title": "seed A"},
                {"source_url": "https://www.douyin.com/video/2222222222", "source_video_id": "2222222222", "title": "seed B"},
            ]
        }

    def test_selects_two_new_distinct_douyin_candidates(self):
        rows = {
            "搞笑短剧": [
                {"platform": "Douyin", "platform_video_id": "3333333333", "url": "https://www.douyin.com/video/3333333333", "title": "new A"},
                {"platform": "Douyin", "platform_video_id": "4444444444", "url": "https://www.douyin.com/video/4444444444", "title": "new B"},
            ]
        }
        result = build_targets(self.config, self.seed, search_fn=lambda q, limit: rows.get(q, []))
        self.assertEqual(result["discovery_mode"], "fresh_public_douyin_search")
        self.assertEqual([x["source_video_id"] for x in result["candidates"]], ["3333333333", "4444444444"])
        self.assertFalse(result["rights_verified"])
        self.assertFalse(result["content_verified"])
        self.assertFalse(result["production_use_approved"])

    def test_rejects_non_douyin_and_duplicate_ids(self):
        rows = [
            {"platform": "Bilibili", "platform_video_id": "5555555555", "url": "https://www.douyin.com/video/5555555555"},
            {"platform": "Douyin", "platform_video_id": "6666666666", "url": "https://www.douyin.com/video/6666666666"},
            {"platform": "Douyin", "platform_video_id": "6666666666", "url": "https://m.douyin.com/video/6666666666"},
        ]
        result = build_targets(self.config, self.seed, search_fn=lambda q, limit: rows)
        self.assertEqual(result["discovery_mode"], "seed_fallback_search_unavailable")
        self.assertEqual([x["source_video_id"] for x in result["candidates"]], ["1111111111", "2222222222"])

    def test_accepts_jingxuan_modal_id_as_official_douyin_candidate(self):
        rows = [
            {"platform": "Douyin", "url": "https://jingxuan.douyin.com/jingxuan?modal_id=7777777777", "title": "modal"},
            {"platform": "Douyin", "url": "https://www.douyin.com/video/8888888888", "title": "video"},
        ]
        result = build_targets(self.config, self.seed, search_fn=lambda q, limit: rows)
        self.assertEqual([x["source_video_id"] for x in result["candidates"]], ["7777777777", "8888888888"])

    def test_rejects_lookalike_hosts_and_malformed_ids(self):
        rows = [
            {"platform": "Douyin", "platform_video_id": "9999999999", "url": "https://douyin.com.attacker.example/video/9999999999"},
            {"platform": "Douyin", "platform_video_id": "short", "url": "https://www.douyin.com/video/short"},
        ]
        result = build_targets(self.config, self.seed, search_fn=lambda q, limit: rows)
        self.assertEqual(result["discovery_mode"], "seed_fallback_search_unavailable")


    def test_rejects_candidate_when_reported_id_conflicts_with_url(self):
        rows = [
            {"platform": "Douyin", "platform_video_id": "1234567890", "url": "https://www.douyin.com/video/9999999999"},
            {"platform": "Douyin", "platform_video_id": "2222222222", "url": "https://www.douyin.com/video/2222222222"},
        ]
        result = build_targets(self.config, self.seed, search_fn=lambda q, limit: rows)
        self.assertEqual(result["discovery_mode"], "seed_fallback_search_unavailable")

    def test_records_search_errors_and_uses_seed_fallback(self):
        result = build_targets(self.config, self.seed, search_fn=lambda q, limit: [{"error": "403 blocked"}])
        self.assertEqual(result["discovery_mode"], "seed_fallback_search_unavailable")
        self.assertEqual(len(result["search_errors"]), 2)
        self.assertEqual(len(result["candidates"]), 2)


if __name__ == "__main__":
    unittest.main()
