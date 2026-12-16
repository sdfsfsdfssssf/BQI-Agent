from pathlib import Path
import json
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DouyinCandidateReviewWorkflowTests(unittest.TestCase):
    def test_targets_are_two_distinct_douyin_candidates_and_not_rights_verified(self):
        targets = json.loads((ROOT / "research/douyin_review_targets.json").read_text(encoding="utf-8"))
        candidates = targets["candidates"]
        self.assertEqual(len(candidates), 2)
        self.assertEqual(targets["platform"], "Douyin")
        self.assertFalse(targets["rights_verified"])
        self.assertFalse(targets["content_verified"])
        self.assertNotEqual(candidates[0]["source_video_id"], candidates[1]["source_video_id"])
        self.assertTrue(all(x["source_url"].startswith("https://www.douyin.com/video/") for x in candidates))

    def test_workflow_is_review_only_and_has_no_publish_action(self):
        workflow = (ROOT / ".github/workflows/douyin-candidate-review.yml").read_text(encoding="utf-8")
        self.assertIn("review_only=True", workflow)
        self.assertIn('cron: "30 1 * * *"', workflow)
        self.assertIn("refresh_douyin_review_targets.py", workflow)
        self.assertIn("source-intake/douyin_review_targets.json", workflow)
        self.assertIn("contents: write", workflow)
        self.assertIn("downloaded_two_distinct_sources", workflow)
        self.assertIn("git push", workflow)
        self.assertIn("no YouTube upload step exists", workflow)
        self.assertNotIn("scripts.publish_daily", workflow)
        self.assertIn("rights are unverified", workflow)
        download_step = workflow.split("- name: Download candidate footage for private internal review only", 1)[1].split("- name:", 1)[0]
        self.assertNotIn("continue-on-error: true", download_step)
        self.assertIn("if: always()", workflow.split("- name: Upload private-review package and diagnostics", 1)[1])


if __name__ == "__main__":
    unittest.main()
