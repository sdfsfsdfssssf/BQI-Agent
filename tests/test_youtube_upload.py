from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from bqi_agent.youtube_upload import upload_approved_plan_item


class YouTubeUploadGateTests(unittest.TestCase):
    def test_blocks_unapproved_script_before_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = root / "plan.json"
            plan.write_text(json.dumps({"ideas": [{
                "rank": 1,
                "scripts": {"short_video": {"status": "draft_needs_editorial_review", "working_title": "Test"}}
            }]}), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "automated_quality_gate"):
                upload_approved_plan_item(plan, 1, "short", root / "video.mp4")

    def test_blocks_missing_real_footage_even_if_script_is_approved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = root / "plan.json"
            plan.write_text(json.dumps({"ideas": [{
                "rank": 1,
                "scripts": {"short_video": {"status": "approved", "working_title": "Test",
                    "beats": [{"time": "00:00-00:05"}],
                    "approval": {"approval_method": "automated_quality_gate", "passed": True,
                                 "checks": {"title": True}}}}
            }]}), encoding="utf-8")
            folder = root / "production"
            folder.mkdir()
            (folder / "idea-01-short-manifest.json").write_text(json.dumps({
                "rights_preflight": {"passed": True},
                "voice_provider": "VieNeu-TTS v3 Turbo (Thái Sơn)"
            }), encoding="utf-8")
            import os
            os.environ["BQI_STOCK_RIGHTS_CONFIRMED"] = "YES"
            try:
                with self.assertRaisesRegex(RuntimeError, "footage thật"):
                    upload_approved_plan_item(plan, 1, "short", root / "video.mp4")
            finally:
                os.environ.pop("BQI_STOCK_RIGHTS_CONFIRMED", None)

    def test_blocks_when_rights_preflight_is_not_passed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = root / "plan.json"
            plan.write_text(json.dumps({"ideas": [{
                "rank": 1,
                "scripts": {"short_video": {"status": "approved", "working_title": "Test",
                    "approval": {"approval_method": "automated_quality_gate", "passed": True,
                                 "checks": {"title": True}}}}
            }]}), encoding="utf-8")
            folder = root / "production"
            folder.mkdir()
            (folder / "idea-01-short-manifest.json").write_text(json.dumps({
                "rights_preflight": {"passed": False}
            }), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "rights_preflight chưa passed"):
                upload_approved_plan_item(plan, 1, "short", root / "video.mp4")


if __name__ == "__main__":
    unittest.main()
