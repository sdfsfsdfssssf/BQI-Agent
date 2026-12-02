import unittest

from bqi_agent.qc import quality_report
from bqi_agent.scripts import make_scripts


class ScriptStudioTests(unittest.TestCase):
    def test_accepts_ranked_rss_item_title_field(self):
        result = make_scripts({"title": "Một tình huống hài hước"})
        self.assertIn("tình huống hài hước", result["topic"])

    def test_long_script_has_substantial_original_narration(self):
        result = make_scripts({"title": "Chuyện vui"})
        words = " ".join(x["narration"] for x in result["long_video"]["sections"]).split()
        self.assertGreater(len(words), 350)
        self.assertEqual(result["long_video"]["status"], "draft_needs_editorial_review")

    def test_generates_long_and_short_drafts(self):
        scripts = make_scripts({"trend_title": "Tình huống hài hước trong lớp học"})
        self.assertEqual(scripts["long_video"]["format"], "long")
        self.assertEqual(scripts["short_video"]["format"], "short")
        self.assertTrue(scripts["topic_fingerprint"])

    def test_drafts_are_not_approved_for_production(self):
        scripts = make_scripts({"trend_title": "Một câu chuyện giải trí"})
        report = quality_report(scripts)
        self.assertFalse(report["approved_for_production"])
        self.assertFalse(report["approved_for_publishing"])
        self.assertTrue(report["long_video_issues"])
        self.assertTrue(report["short_video_issues"])


if __name__ == "__main__":
    unittest.main()
