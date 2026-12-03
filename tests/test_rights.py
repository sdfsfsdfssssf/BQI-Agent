import unittest

from bqi_agent.rights import asset_rights_review_passed, all_asset_rights_reviews_passed


class RightsReviewTests(unittest.TestCase):
    def approved_asset(self):
        return {"rights_review": {
            "decision": "approved",
            "reviewed_by": "reviewer",
            "reviewed_at": "2026-12-03T10:00:00+09:00",
            "rights_basis": "Documented license and content inspection",
            "likeness_release": "not_applicable",
            "property_release": "cleared",
            "trademark_review": "not_applicable",
        }}

    def test_accepts_complete_documented_review(self):
        self.assertTrue(asset_rights_review_passed(self.approved_asset()))

    def test_rejects_missing_review(self):
        self.assertFalse(asset_rights_review_passed({}))

    def test_rejects_missing_reviewer_or_timestamp(self):
        asset = self.approved_asset()
        asset["rights_review"]["reviewed_by"] = ""
        self.assertFalse(asset_rights_review_passed(asset))

    def test_rejects_timezone_free_review_timestamp(self):
        asset = self.approved_asset()
        asset["rights_review"]["reviewed_at"] = "2026-12-03T10:00:00"
        self.assertFalse(asset_rights_review_passed(asset))

    def test_rejects_unresolved_likeness_or_trademark(self):
        asset = self.approved_asset()
        asset["rights_review"]["likeness_release"] = "unknown"
        self.assertFalse(asset_rights_review_passed(asset))

    def test_all_assets_must_pass(self):
        good = self.approved_asset()
        self.assertTrue(all_asset_rights_reviews_passed([good, good]))
        self.assertFalse(all_asset_rights_reviews_passed([good, {}]))


if __name__ == "__main__":
    unittest.main()
