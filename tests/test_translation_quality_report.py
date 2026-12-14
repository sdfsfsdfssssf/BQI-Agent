import json
import tempfile
import unittest
from pathlib import Path

from scripts.translation_quality_report import build_report


class TranslationQualityReportTests(unittest.TestCase):
    def test_flags_cjk_and_keeps_human_review_mandatory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "in"
            output = root / "out"
            source.mkdir()
            (source / "clip.bilingual.zh-vi.json").write_text(json.dumps({
                "source_file": "clip.mp4",
                "segments": [
                    {"text_zh": "你好世界", "text_vi": "Xin chào"},
                    {"text_zh": "再见", "text_vi": "你好"},
                ],
            }, ensure_ascii=False), encoding="utf-8")
            report = build_report(source, output)
            self.assertTrue(report["human_review_required"])
            self.assertFalse(report["automatic_approval"])
            self.assertEqual(report["total_flags"], 1)
            saved = json.loads((output / "translation-qa.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["files"][0]["flags"][0]["reason"], "possible_untranslated_chinese")

    def test_missing_translation_is_flagged(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "in"
            source.mkdir()
            (source / "x.bilingual.zh-vi.json").write_text(json.dumps({
                "segments": [{"text_zh": "你好", "text_vi": ""}]
            }), encoding="utf-8")
            report = build_report(source, root / "out")
            self.assertEqual(report["total_flags"], 1)


if __name__ == "__main__":
    unittest.main()
