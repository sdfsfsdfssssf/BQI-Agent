import unittest

from bqi_agent.scoring import score_item


CONFIG = {
    "allowed_topics": ["hài hước", "phim ngắn", "giải trí"],
    "excluded_topics": ["chính trị", "tôn giáo", "thời trang", "công nghệ", "AI", "trí tuệ nhân tạo"],
    "minimum_score": 2,
}


class ScoringTests(unittest.TestCase):
    def test_allowed_entertainment_topic_is_accepted(self):
        score, reasons, accepted = score_item({"title": "Phim ngắn hài hước khiến khán giả bật cười"}, CONFIG)
        self.assertGreaterEqual(score, 2)
        self.assertTrue(accepted)
        self.assertTrue(reasons)

    def test_excluded_topic_is_rejected(self):
        score, _, accepted = score_item({"title": "Tin công nghệ giải trí mới"}, CONFIG)
        self.assertEqual(score, -100)
        self.assertFalse(accepted)

    def test_ai_topic_is_rejected_as_a_whole_word(self):
        score, reasons, accepted = score_item({"title": "Phim ngắn AI: Giải trí hay hệ lụy?"}, CONFIG)
        self.assertEqual(score, -100)
        self.assertFalse(accepted)
        self.assertIn("ai", reasons[0])

    def test_comedy_word_hai_is_not_mistaken_for_ai(self):
        _, _, accepted = score_item({"title": "Phim ngắn hài hước khiến khán giả bật cười"}, CONFIG)
        self.assertTrue(accepted)

    def test_chinese_short_comedy_metadata_is_ranked(self):
        score, reasons, accepted = score_item({"title": "抖音热门搞笑短视频：生活反转挑战"}, CONFIG)
        self.assertGreaterEqual(score, 2)
        self.assertTrue(accepted)
        self.assertTrue(any("搞笑" in item or "短视频" in item for item in reasons))


if __name__ == "__main__":
    unittest.main()
