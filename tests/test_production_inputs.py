import unittest
import json

from scripts.validate_production_inputs import validate_production_inputs


class ProductionInputValidationTests(unittest.TestCase):
    def package(self):
        evidence = {
            "segments": [
                {"speaker": "Host"},
                {"speaker": "Character A"},
            ]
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

    def test_accepts_complete_production_inputs(self):
        evidence, approval, voices = self.package()
        ready, reasons = validate_production_inputs(
            evidence, approval, voices, source_evidence_valid=True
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


if __name__ == "__main__":
    unittest.main()
