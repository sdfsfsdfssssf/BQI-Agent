import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class CompanyCharterTests(unittest.TestCase):
    def test_charter_has_executive_and_departments(self):
        charter = json.loads((ROOT / "company.json").read_text(encoding="utf-8"))
        ids = {item["id"] for item in charter["executive_board"]}
        self.assertTrue({"owner", "ceo", "coo", "cto", "cco", "cro", "cmo", "cfo", "clo", "cqo"}.issubset(ids))
        self.assertGreaterEqual(len(charter["departments"]), 8)

    def test_excluded_revenue_streams_remain_excluded(self):
        charter = json.loads((ROOT / "company.json").read_text(encoding="utf-8"))
        self.assertEqual(set(charter["excluded_monetization"]), {"LIVE Gifts", "Digital Products"})

    def test_no_fake_initial_metrics(self):
        state = json.loads((ROOT / "company.json").read_text(encoding="utf-8"))["initial_state"]
        self.assertEqual(state["agents_online"], 0)
        self.assertEqual(state["active_jobs"], 0)
        self.assertEqual(state["published_posts"], 0)
        self.assertEqual(state["revenue_vnd"], 0)

if __name__ == "__main__":
    unittest.main()
