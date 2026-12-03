import unittest
from unittest.mock import patch
import sys
from types import SimpleNamespace

from bqi_agent.translation import translate_source_evidence, TranslationError


class TranslationTests(unittest.TestCase):
    def evidence(self):
        return {
            "content_verified": True,
            "source_language": "zh-CN",
            "segments": [
                {"source_text": f"中文第{i}句", "visual_description": f"Cảnh {i}", "speaker": "A"}
                for i in range(1, 7)
            ],
        }

    def test_missing_chinese_segments_are_translated_locally_and_marked_unreviewed(self):
        class FakeTranslator:
            def translate(self, text):
                return f"Bản dịch: {text}"
        fake = SimpleNamespace(get_translation_from_codes=lambda source, target: FakeTranslator())
        with patch.dict(sys.modules, {"argostranslate": SimpleNamespace(translate=fake)}):
            result = translate_source_evidence(self.evidence())
        self.assertEqual(result["segments"][0]["vietnamese_translation"], "Bản dịch: 中文第1句")
        self.assertEqual(result["translation_metadata"]["status"], "machine_translated_pending_human_review")
        self.assertTrue(result["content_verified"])
        self.assertTrue(result["translation_metadata"]["semantic_review_required"])

    def test_human_translations_are_preserved_without_argos_dependency(self):
        evidence = self.evidence()
        for index, segment in enumerate(evidence["segments"], start=1):
            segment["vietnamese_translation"] = f"Dịch do người cung cấp {index}"
        result = translate_source_evidence(evidence)
        self.assertEqual(result["segments"][0]["vietnamese_translation"], "Dịch do người cung cấp 1")
        self.assertEqual(result["translation_metadata"]["status"], "human_supplied")
        self.assertEqual(result["translation_metadata"]["translated_segments"], 0)

    def test_partial_human_translation_is_preserved_while_missing_segments_are_translated(self):
        evidence = self.evidence()
        evidence["segments"][0]["vietnamese_translation"] = "Dịch do người cung cấp"
        class FakeTranslator:
            def translate(self, text):
                return f"Bản dịch máy: {text}"
        fake = SimpleNamespace(get_translation_from_codes=lambda source, target: FakeTranslator())
        with patch.dict(sys.modules, {"argostranslate": SimpleNamespace(translate=fake)}):
            result = translate_source_evidence(evidence)
        self.assertEqual(result["segments"][0]["vietnamese_translation"], "Dịch do người cung cấp")
        self.assertEqual(result["translation_metadata"]["translated_segments"], 5)

    def test_empty_translation_fails_closed(self):
        class FakeTranslator:
            def translate(self, text):
                return " "
        fake = SimpleNamespace(get_translation_from_codes=lambda source, target: FakeTranslator())
        with patch.dict(sys.modules, {"argostranslate": SimpleNamespace(translate=fake)}):
            with self.assertRaisesRegex(TranslationError, "rỗng"):
                translate_source_evidence(self.evidence())

    def test_non_chinese_auto_translation_is_rejected(self):
        evidence = self.evidence()
        evidence["source_language"] = "en"
        with self.assertRaisesRegex(TranslationError, "Chinese"):
            translate_source_evidence(evidence)


if __name__ == "__main__":
    unittest.main()
