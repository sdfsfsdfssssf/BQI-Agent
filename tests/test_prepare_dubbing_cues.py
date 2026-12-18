import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts.prepare_dubbing_cues import build_dubbing_sheet


class PrepareDubbingCuesTests(unittest.TestCase):
    def test_creates_editable_cues_without_guessing_speakers(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "clip.bilingual.zh-vi.json"
            source.write_text(json.dumps({
                "source_file": "clip.mp4",
                "segments": [
                    {"start": 0.5, "end": 1.7, "text_zh": "你好", "text_vi": "Xin chào"}
                ]
            }, ensure_ascii=False), encoding="utf-8")
            result = build_dubbing_sheet(source, root / "out")
            self.assertEqual(result["cue_count"], 1)
            with (root / "out" / "clip.dubbing-cues.csv").open(encoding="utf-8-sig") as handle:
                row = next(csv.DictReader(handle))
            self.assertEqual(row["speaker_id"], "")
            self.assertEqual(row["voice_id"], "")
            self.assertIn("pending_human", row["review_status"])
            payload = json.loads((root / "out" / "clip.dubbing-cues.json").read_text(encoding="utf-8"))
            self.assertFalse(payload["automatic_voice_assignment"])

    def test_rejects_invalid_timestamps(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "bad.bilingual.zh-vi.json"
            source.write_text(json.dumps({"segments": [{"start": 2, "end": 1}]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Timestamp"):
                build_dubbing_sheet(source, root / "out")

    def test_imports_diarization_labels_and_translation_fields_without_assigning_voice(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "clip.bilingual.zh-vi.json"
            source.write_text(json.dumps({
                "source_file": "clip.mp4",
                "segments": [{
                    "start": 0.5, "end": 1.7,
                    "source_text": "你好", "vietnamese_translation": "Xin chào",
                    "speaker": "SPEAKER_00",
                }]
            }, ensure_ascii=False), encoding="utf-8")
            build_dubbing_sheet(source, root / "out")
            with (root / "out" / "clip.dubbing-cues.csv").open(encoding="utf-8-sig") as handle:
                row = next(csv.DictReader(handle))
            self.assertEqual(row["text_zh"], "你好")
            self.assertEqual(row["text_vi"], "Xin chào")
            self.assertEqual(row["speaker_id"], "SPEAKER_00")
            self.assertEqual(row["voice_id"], "")
            self.assertIn("pending_visual_identity", row["review_status"])


if __name__ == "__main__":
    unittest.main()
