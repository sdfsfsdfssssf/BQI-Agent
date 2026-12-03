import unittest

from bqi_agent.editorial_approval import attach_editorial_approval, scripts_sha256, validate_editorial_approval


class EditorialApprovalTests(unittest.TestCase):
    def scripts(self):
        return {"source_evidence": {"source_url": "https://source.example/video", "transcript": "Nội dung gốc"}, "source_metadata": {"platform": "Bilibili"}, "long_video": {"sections": [{"narration": "Lời thoại"}]}, "short_video": {"beats": [{"dialogue": "Rút gọn"}]}}

    def approval(self, scripts):
        return {"decision": "approved", "reviewer": "editor@example.com", "approved_at": "2026-12-03T10:00:00+07:00", "matched_trend_title": "Tiêu đề xu hướng", "script_sha256": scripts_sha256(scripts), "approved_formats": ["long", "short"]}

    def test_accepts_hash_bound_approval_for_both_formats(self):
        scripts = self.scripts()
        result = attach_editorial_approval(scripts, self.approval(scripts), "Tiêu đề xu hướng")
        self.assertTrue(result["long_video"]["approval"]["passed"])
        self.assertTrue(result["short_video"]["approval"]["passed"])

    def test_rejects_changed_script(self):
        scripts = self.scripts()
        approval = self.approval(scripts)
        scripts["long_video"]["sections"][0]["narration"] = "Đã sửa"
        passed, reason = validate_editorial_approval(scripts, approval, "Tiêu đề xu hướng")
        self.assertFalse(passed)
        self.assertIn("hash", reason)

    def test_rejects_changed_source_evidence(self):
        scripts = self.scripts()
        approval = self.approval(scripts)
        scripts["source_evidence"]["transcript"] = "Nguồn đã bị thay đổi"
        passed, reason = validate_editorial_approval(scripts, approval, "Tiêu đề xu hướng")
        self.assertFalse(passed)
        self.assertIn("hash", reason)

    def test_rejects_missing_format(self):
        scripts = self.scripts()
        approval = self.approval(scripts)
        approval["approved_formats"] = ["long"]
        passed, _ = validate_editorial_approval(scripts, approval, "Tiêu đề xu hướng")
        self.assertFalse(passed)

    def test_rejects_timezone_free_timestamp(self):
        scripts = self.scripts()
        approval = self.approval(scripts)
        approval["approved_at"] = "2026-12-03T10:00:00"
        passed, _ = validate_editorial_approval(scripts, approval, "Tiêu đề xu hướng")
        self.assertFalse(passed)


if __name__ == "__main__":
    unittest.main()
