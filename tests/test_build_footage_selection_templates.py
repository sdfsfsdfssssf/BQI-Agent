import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts.build_footage_selection_templates import build_template


class FootageSelectionTemplateTests(unittest.TestCase):
    def test_creates_unapproved_selection_rows_from_visual_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            board = root / "clip" / "visual-review.json"
            board.parent.mkdir()
            board.write_text(json.dumps({
                "source_video": "source.mp4",
                "segments": [{
                    "index": 4, "start": 2.25, "end": 3.5,
                    "text_zh": "你好", "text_vi": "Xin chào",
                    "translation_status": "machine_draft"
                }]
            }, ensure_ascii=False), encoding="utf-8")
            output = build_template(board, root / "out")
            with output.open(encoding="utf-8-sig", newline="") as handle:
                row = next(csv.DictReader(handle))
            self.assertEqual(row["include"], "false")
            self.assertEqual(row["review_status"], "pending")
            self.assertEqual(row["speaker_id"], "")
            self.assertEqual(row["voice_id"], "")
            self.assertEqual(row["in_seconds"], "2.250")
            self.assertEqual(row["out_seconds"], "3.500")

    def test_rejects_invalid_segment_timestamps(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            board = root / "visual-review.json"
            board.write_text(json.dumps({"segments": [{"start": 5, "end": 4}]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Invalid source time"):
                build_template(board, root / "out")


if __name__ == "__main__":
    unittest.main()
