import unittest

from bqi_agent.editorial import auto_review_scripts
from bqi_agent.scripts import make_scripts


class EditorialGateTests(unittest.TestCase):
    def test_rss_headline_only_cannot_approve_generated_comedy(self):
        scripts = make_scripts({"trend_title": "Một câu chuyện giải trí vui nhộn"})
        result = auto_review_scripts(
            scripts,
            {"excluded_topics": ["chính trị", "tôn giáo", "công nghệ", "thời trang", "AI"]},
        )
        self.assertFalse(result["long"]["passed"])
        self.assertFalse(result["short"]["passed"])
        self.assertFalse(result["long"]["checks"]["source_evidence_verified"])
        self.assertFalse(result["short"]["checks"]["source_evidence_verified"])
        self.assertNotEqual(scripts["long_video"]["status"], "approved")
        self.assertNotEqual(scripts["short_video"]["status"], "approved")

    def test_rejects_excluded_topic_in_script(self):
        scripts = make_scripts({"trend_title": "Một câu chuyện giải trí"})
        scripts["short_video"]["beats"][1]["dialogue"] += " Hôm nay chúng ta bàn về chính trị."
        result = auto_review_scripts(scripts, {"excluded_topics": ["chính trị"]})
        self.assertFalse(result["short"]["passed"])
        self.assertFalse(result["short"]["checks"]["excluded_topics_clear"])
        self.assertNotEqual(scripts["short_video"]["status"], "approved")

    def test_daily_verifier_does_not_claim_missing_unapproved_videos(self):
        import json
        import tempfile
        from pathlib import Path
        from scripts.verify_daily import verify_plan

        with tempfile.TemporaryDirectory() as folder:
            plan = {
                "ideas": [{
                    "rank": 1,
                    "scripts": {
                        "long_video": {"approval": {"passed": False}},
                        "short_video": {"approval": {"passed": False}},
                    },
                }]
            }
            path = Path(folder) / "plan.json"
            path.write_text(json.dumps(plan), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "BLOCKED: source-led editorial approval is missing"):
                verify_plan(path)


if __name__ == "__main__":
    unittest.main()
