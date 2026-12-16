import unittest
import json

import os
import tempfile
from unittest.mock import patch

from scripts.validate_production_inputs import _load_input, validate_production_inputs


class ProductionInputValidationTests(unittest.TestCase):
    def package(self):
        def source(url):
            return {
                "source_url": url,
                "platform": "Douyin",
                "working_title_vi": "Câu chuyện đảo chiều bất ngờ",
                "content_verified": True,
                "verification_method": "Đối chiếu video và transcript",
                "download_authorized": True,
                "download_authorization_basis": "Video do BQI sở hữu",
                "translation_metadata": {"status": "human_supplied"},
                "segments": [
                    {"speaker": "Host" if i % 2 else "Character A", "source_text": f"原文 {i}",
                     "vietnamese_translation": f"Bản dịch {i}",
                     "visual_description": f"Cảnh {i}"}
                    for i in range(6)
                ],
            }
        evidence = {
            "matched_trend_title": "Verified trend",
            "long_video_source": source("https://www.douyin.com/video/1234567890"),
            "short_video_source": source("https://www.douyin.com/video/9876543210"),
        }
        approval = {
            "decision": "approved",
            "reviewer": "BQI reviewer",
            "script_sha256": "a" * 64,
            "approved_formats": ["long", "short"],
            "matched_trend_title": "Verified trend",
            "approved_at": "2026-12-03T10:00:00+07:00",
        }
        voices = {"Host": "Thái Sơn", "Character A": "Mai Anh"}
        return json.dumps(evidence), json.dumps(approval), json.dumps(voices)

    def test_load_input_uses_file_when_secret_is_malformed_json(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "input.json")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write('{"valid": true}')
            with patch.dict(os.environ, {"BROKEN_SECRET": "{not-json"}):
                loaded = _load_input(
                    "BROKEN_SECRET", "FALLBACK_PATH", path,
                    fallback_on_invalid_json_object=True,
                )
            self.assertEqual(json.loads(loaded), {"valid": True})

    def test_load_input_prefers_valid_secret_over_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "input.json")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write('{"source": "file"}')
            with patch.dict(os.environ, {"VALID_SECRET": '{"source": "secret"}'}):
                loaded = _load_input(
                    "VALID_SECRET", "FALLBACK_PATH", path,
                    fallback_on_invalid_json_object=True,
                )
            self.assertEqual(json.loads(loaded), {"source": "secret"})

    def test_accepts_complete_production_inputs(self):
        evidence, approval, voices = self.package()
        ready, reasons = validate_production_inputs(
            evidence, approval, voices, source_evidence_valid=True
        )
        self.assertTrue(ready)
        self.assertEqual(reasons, [])

    def test_accepts_markdown_fenced_json_inputs(self):
        evidence, _approval, voices = self.package()
        ready, reasons = validate_production_inputs(
            "```json\n" + evidence + "\n```",
            "",
            "```json\n" + voices + "\n```",
            source_evidence_valid=True,
        )
        self.assertTrue(ready)
        self.assertEqual(reasons, [])

    def test_accepts_missing_human_approval_for_scheduled_automated_gate(self):
        evidence, _approval, voices = self.package()
        ready, reasons = validate_production_inputs(
            evidence, "", voices, source_evidence_valid=True
        )
        self.assertTrue(ready)
        self.assertEqual(reasons, [])

    def test_blocks_when_source_evidence_validator_failed_with_actionable_reason(self):
        evidence, approval, voices = self.package()
        ready, reasons = validate_production_inputs(
            evidence, approval, voices, source_evidence_valid=False
        )
        self.assertFalse(ready)
        self.assertTrue(any("source evidence failed validation" in reason for reason in reasons))

    def test_blocks_when_any_character_has_no_voice_mapping(self):
        evidence, approval, _ = self.package()
        ready, reasons = validate_production_inputs(
            evidence, approval, json.dumps({"Host": "Thái Sơn"}),
            source_evidence_valid=True
        )
        self.assertFalse(ready)
        self.assertTrue(any("Character A" in reason for reason in reasons))

    def test_allows_missing_speaker_map_using_default_voice(self):
        evidence, _approval, _voices = self.package()
        ready, reasons = validate_production_inputs(
            evidence, "", "", source_evidence_valid=True
        )
        self.assertTrue(ready)
        self.assertEqual(reasons, [])

    def test_blocks_approval_for_different_source_trend(self):
        evidence, approval, voices = self.package()
        value = json.loads(approval)
        value["matched_trend_title"] = "A different trend"
        ready, reasons = validate_production_inputs(
            evidence, json.dumps(value), voices, source_evidence_valid=True
        )
        self.assertFalse(ready)
        self.assertTrue(any("does not match" in reason for reason in reasons))

    def test_blocks_approval_when_formats_are_not_a_list(self):
        evidence, approval, voices = self.package()
        value = json.loads(approval)
        value["approved_formats"] = "long,short"
        ready, reasons = validate_production_inputs(
            evidence, json.dumps(value), voices, source_evidence_valid=True
        )
        self.assertFalse(ready)
        self.assertTrue(any("explicitly approved" in reason for reason in reasons))

    def test_blocks_approval_without_timezone(self):
        evidence, approval, voices = self.package()
        value = json.loads(approval)
        value["approved_at"] = "2026-12-03T10:00:00"
        ready, reasons = validate_production_inputs(
            evidence, json.dumps(value), voices, source_evidence_valid=True
        )
        self.assertFalse(ready)
        self.assertTrue(any("timezone" in reason for reason in reasons))

    def test_blocks_approval_with_invalid_script_hash(self):
        evidence, approval, voices = self.package()
        value = json.loads(approval)
        value["script_sha256"] = "not-a-hash"
        ready, reasons = validate_production_inputs(
            evidence, json.dumps(value), voices, source_evidence_valid=True
        )
        self.assertFalse(ready)
        self.assertTrue(any("SHA-256" in reason for reason in reasons))

    def test_accepts_multiple_source_packages_and_unions_speaker_mappings(self):
        evidence, approval, _ = self.package()
        packages = [json.loads(evidence)]
        packages.append({
            "matched_trend_title": "Another verified trend",
            "segments": [{"speaker": "Character B"}],
        })
        voices = {"Host": "Thái Sơn", "Character A": "Mai Anh", "Character B": "Minh Khang"}
        ready, reasons = validate_production_inputs(
            json.dumps(packages), approval, json.dumps(voices), source_evidence_valid=True
        )
        self.assertTrue(ready)
        self.assertEqual(reasons, [])

    def test_accepts_approval_matching_one_of_multiple_source_packages(self):
        evidence, approval, voices = self.package()
        packages = [json.loads(evidence)]
        packages.append({"matched_trend_title": "Another verified trend", "segments": []})
        ready, reasons = validate_production_inputs(
            json.dumps(packages), approval, voices, source_evidence_valid=True
        )
        self.assertTrue(ready)
        self.assertEqual(reasons, [])

    def test_blocks_approval_not_matching_any_source_package(self):
        evidence, approval, voices = self.package()
        packages = [json.loads(evidence)]
        packages.append({"matched_trend_title": "Another verified trend", "segments": []})
        value = json.loads(approval)
        value["matched_trend_title"] = "Unrelated title"
        ready, reasons = validate_production_inputs(
            json.dumps(packages), json.dumps(value), voices, source_evidence_valid=True
        )
        self.assertFalse(ready)
        self.assertTrue(any("does not match any supplied" in reason for reason in reasons))



    def test_malformed_segments_block_gracefully_without_crashing(self):
        for malformed in (None, "not-a-list", 7, {"speaker": "A"}):
            evidence = {"segments": malformed}
            ready, reasons = validate_production_inputs(
                json.dumps(evidence), "", json.dumps({"Narrator": "Thái Sơn"}),
                source_evidence_valid=False,
            )
            self.assertFalse(ready)
            self.assertTrue(reasons)


if __name__ == "__main__":
    unittest.main()
