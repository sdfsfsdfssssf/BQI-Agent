import unittest
from bqi_agent.editorial import auto_review_scripts
from bqi_agent.scripts import make_scripts

class EditorialGateTests(unittest.TestCase):
    def test_generated_comedy_scripts_pass_conservative_gate(self):
        scripts = make_scripts({"trend_title": "Một câu chuyện giải trí vui nhộn"})
        result = auto_review_scripts(scripts, {"excluded_topics": ["chính trị", "tôn giáo", "công nghệ", "thời trang", "AI"]})
        self.assertTrue(result["long"]["passed"], result["long"]["issues"])
        self.assertTrue(result["short"]["passed"], result["short"]["issues"])
        self.assertEqual(scripts["long_video"]["status"], "approved")
        self.assertEqual(scripts["short_video"]["approval"]["approval_method"], "automated_quality_gate")

    def test_rejects_excluded_topic_in_script(self):
        scripts = make_scripts({"trend_title": "Một câu chuyện giải trí"})
        scripts["short_video"]["beats"][1]["dialogue"] += " Hôm nay chúng ta bàn về chính trị."
        result = auto_review_scripts(scripts, {"excluded_topics": ["chính trị"]})
        self.assertFalse(result["short"]["passed"])
        self.assertNotEqual(scripts["short_video"]["status"], "approved")

if __name__ == "__main__":
    unittest.main()
