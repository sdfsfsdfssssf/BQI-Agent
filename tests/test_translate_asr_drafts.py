import json
import tempfile
import unittest
from pathlib import Path

from scripts.translate_asr_drafts import DraftTranslationError, translate_asr_file


class FakeTranslator:
    def translate(self, text):
        return "VI: " + text


class TranslateAsrDraftTests(unittest.TestCase):
    def test_creates_vietnamese_srt_and_preserves_timestamps(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "clip.transcript.zh.json"
            source.write_text(json.dumps({
                "source_file": "clip.mp4",
                "language": "zh",
                "segments": [
                    {"start": 1.25, "end": 2.5, "text_zh": "你好"},
                    {"start": 3, "end": 4.125, "text_zh": "再见"},
                ],
            }, ensure_ascii=False), encoding="utf-8")
            result = translate_asr_file(source, root / "out", FakeTranslator())
            self.assertEqual(result["segments"], 2)
            srt = (root / "out" / "clip.vi.machine-draft.srt").read_text(encoding="utf-8")
            self.assertIn("00:00:01,250 --> 00:00:02,500", srt)
            self.assertIn("VI: 你好", srt)
            data = json.loads((root / "out" / "clip.bilingual.zh-vi.json").read_text(encoding="utf-8"))
            self.assertEqual(data["translation_status"], "machine_translated_pending_human_review")
            self.assertIsNone(data["segments"][0]["visual_description"])
            self.assertIsNone(data["segments"][0]["speaker"])

    def test_empty_machine_translation_fails(self):
        class EmptyTranslator:
            def translate(self, text):
                return ""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "clip.transcript.zh.json"
            source.write_text(json.dumps({"segments": [{"start": 0, "end": 1, "text_zh": "你好"}]}), encoding="utf-8")
            with self.assertRaisesRegex(DraftTranslationError, "rỗng"):
                translate_asr_file(source, root / "out", EmptyTranslator())


if __name__ == "__main__":
    unittest.main()
