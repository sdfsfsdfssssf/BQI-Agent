import unittest

from bqi_agent.scoring import score_item


CONFIG = {
    "allowed_topics": ["hài hước", "phim ngắn", "giải trí"],
    "excluded_topics": ["chính trị", "tôn giáo", "thời trang", "công nghệ"],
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


if __name__ == "__main__":
    unittest.main()
