from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.verify_daily import verify_plan, main, _is_expected_block, _set_github_output
from bqi_agent.editorial_approval import scripts_sha256


class VerifyDailyTests(unittest.TestCase):
    def _make_package(self, root: Path, *, audio: bool = True, subtitles: bool = True):
        plan = root / "plan-2026-12-02.json"
        scripts = {
            "long_video": {"status": "approved"},
            "short_video": {"status": "approved"},
        }
        digest = scripts_sha256(scripts)
        for key in ("long_video", "short_video"):
            scripts[key]["approval"] = {
                "approval_method": "hash_bound_human_editorial_review",
                "passed": True,
                "reviewer": "BQI reviewer",
                "approved_at": "2026-12-03T10:00:00+07:00",
                "script_sha256": digest,
                "checks": {"source_evidence_verified": True, "script_reviewed": True},
            }
        plan.write_text(json.dumps({"ideas": [{
            "rank": 1,
            "source_content_verified": True,
            "production_mode": "source_led_verified",
            "scripts": scripts,
        }]}), encoding="utf-8")
        production = root / "production"
        for fmt in ("long", "short"):
            folder = production / f"idea-01-{fmt}"
            folder.mkdir(parents=True)
            (folder / f"preview-{fmt}.mp4").write_bytes(b"mp4")
            (production / f"idea-01-{fmt}-voice.wav").write_bytes(b"wav")
            (production / f"idea-01-{fmt}-manifest.json").write_text(
                json.dumps({"audio_included": True}), encoding="utf-8"
            )
            (folder / f"preview-{fmt}.qc.json").write_text(json.dumps({
                "passed_preview_technical_qc": audio and subtitles,
                "checks": {
                    "has_audio": audio,
                    "has_embedded_subtitles": subtitles,
                },
            }), encoding="utf-8")
        return plan

    def test_accepts_nested_media_qc_checks_for_both_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._make_package(Path(tmp))
            outputs = verify_plan(plan)
            self.assertEqual(len(outputs), 2)
            self.assertTrue(all(Path(path).is_file() for path in outputs))

    def test_can_verify_long_and_short_independently(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._make_package(Path(tmp))
            outputs = verify_plan(plan, formats=("long",))
            self.assertEqual(len(outputs), 1)
            self.assertIn("preview-long.mp4", outputs[0])
            outputs = verify_plan(plan, formats=("short",))
            self.assertEqual(len(outputs), 1)
            self.assertIn("preview-short.mp4", outputs[0])

    def test_rejects_missing_audio_or_embedded_subtitles(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._make_package(Path(tmp), audio=False, subtitles=False)
            with self.assertRaisesRegex(RuntimeError, "không có âm thanh hợp lệ"):
                verify_plan(plan)

    def test_blocks_when_scripts_are_not_source_approved(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / "plan-2026-12-02.json"
            plan.write_text(json.dumps({"ideas": [{
                "rank": 1,
                "scripts": {},
            }]}), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "(?i)không có ý tưởng nguồn đã xác minh"):
                verify_plan(plan)

    def test_reports_missing_deliverables_without_crashing_on_json_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._make_package(Path(tmp))
            (Path(tmp) / "production/idea-01-long-voice.wav").unlink()
            with self.assertRaisesRegex(RuntimeError, "thiếu hoặc rỗng"):
                verify_plan(plan)

    def test_expected_input_blocks_are_not_technical_failures(self):
        self.assertTrue(_is_expected_block("BLOCKED: approval missing"))
        self.assertTrue(_is_expected_block("NO_CANDIDATE: none accepted"))
        self.assertFalse(_is_expected_block("long: technical QC failed"))

    def test_writes_readiness_output_for_workflow_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "github-output.txt"
            with patch.dict(os.environ, {"GITHUB_OUTPUT": str(output)}):
                _set_github_output(False)
            self.assertTrue(output.read_text(encoding="utf-8").startswith("ready=false"))

    def test_main_returns_nonzero_when_no_plan_exists(self):
        with patch("scripts.verify_daily.Path.glob", return_value=[]), patch("sys.argv", ["verify_daily"]):
            self.assertEqual(main(), 1)

    def test_main_returns_nonzero_for_expected_production_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / "plan-blocked.json"
            plan.write_text(json.dumps({"ideas": [{
                "rank": 1,
                "scripts": {},
            }]}), encoding="utf-8")
            with patch("scripts.verify_daily.Path.glob", return_value=[plan]), patch("sys.argv", ["verify_daily"]):
                self.assertEqual(main(), 1)


if __name__ == "__main__":
    unittest.main()
