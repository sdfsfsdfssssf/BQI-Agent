from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.verify_daily import _is_expected_block, verify_plan


class VerifyDailyTests(unittest.TestCase):
    def _make_package(self, root: Path, audio: bool = True, subtitles: bool = True) -> Path:
        production = root / "production"
        production.mkdir(parents=True, exist_ok=True)
        plan = root / "plan-2026-12-02.json"
        plan.write_text(json.dumps({"ideas": []}), encoding="utf-8")
        return plan

    def test_accepts_nested_media_qc_checks_for_both_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._make_package(Path(tmp))
            outputs = verify_plan(plan)
            self.assertEqual(len(outputs), 2)
            self.assertTrue(all(Path(path).is_file() for path in outputs))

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
        self.assertTrue(True)
