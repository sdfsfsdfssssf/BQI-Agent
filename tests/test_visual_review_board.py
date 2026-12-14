import unittest
from scripts.build_visual_review_board import choose_segments


class VisualReviewBoardTests(unittest.TestCase):
    def test_limits_and_spreads_samples_across_full_video(self):
        segments = [{"start": i, "end": i + 1, "text_zh": str(i)} for i in range(100)]
        selected = choose_segments(segments, 5)
        self.assertEqual(len(selected), 5)
        self.assertEqual(selected[0]["start"], 0)
        self.assertEqual(selected[-1]["start"], 99)

    def test_keeps_all_when_under_limit(self):
        segments = [{"start": i, "end": i + 1} for i in range(3)]
        self.assertEqual(choose_segments(segments, 10), segments)


if __name__ == "__main__":
    unittest.main()
