import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.build_footage_edit_plan import build_edit_plan


class BuildFootageEditPlanTests(unittest.TestCase):
    def _fixture(self, root: Path, status="approved", include="true"):
        for name, content in (("source.mp4", b"video"), ("voice.wav", b"voice"), ("vi.srt", b"1\\n00:00:00,000 --> 00:00:02,000\\nXin chao\\n")):
            (root / name).write_bytes(content)
        csv_path = root / "selection.csv"
        fields = ["include", "in_seconds", "out_seconds", "speaker_id", "voice_id", "visual_match_note", "review_status"]
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerow({
                "include": include, "in_seconds": "0.5", "out_seconds": "2.5",
                "speaker_id": "narrator", "voice_id": "vi-neutral-01",
                "visual_match_note": "Narration describes the visible office scene.",
                "review_status": status,
            })
        return csv_path

    def test_builds_hash_pinned_plan_from_approved_human_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csv_path = self._fixture(root)
            plan_path = build_edit_plan(root, csv_path, "source.mp4", "voice.wav", "vi.srt", "long")
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
            self.assertEqual(plan["video_format"], "long")
            self.assertEqual(plan["human_review_status"], "approved_segment_selection")
            self.assertEqual(plan["segments"][0]["sha256"], hashlib.sha256(b"video").hexdigest())
            self.assertEqual(plan["segments"][0]["speaker_id"], "narrator")
            self.assertEqual(plan["reuse_rights_status"], "unknown")

    def test_preserves_nested_media_paths_and_resolves_csv_from_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csv_path = self._fixture(root)
            media = root / "media"
            media.mkdir()
            for name in ("source.mp4", "voice.wav", "vi.srt"):
                (root / name).replace(media / name)
            plan_path = build_edit_plan(
                root, Path("selection.csv"), "media/source.mp4",
                "media/voice.wav", "media/vi.srt", "short"
            )
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
            self.assertEqual(plan["segments"][0]["source"], "media/source.mp4")
            self.assertEqual(plan["voiceover"], "media/voice.wav")
            self.assertEqual(plan["subtitles"], "media/vi.srt")

    def test_rejects_selected_unapproved_segment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csv_path = self._fixture(root, status="pending")
            with self.assertRaisesRegex(ValueError, "not human-approved"):
                build_edit_plan(root, csv_path, "source.mp4", "voice.wav", "vi.srt", "long")

    def test_rejects_missing_voice_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csv_path = self._fixture(root)
            with csv_path.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            rows[0]["voice_id"] = ""
            with csv_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "speaker_id and voice_id"):
                build_edit_plan(root, csv_path, "source.mp4", "voice.wav", "vi.srt", "long")

    def test_rejects_no_selected_segments(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csv_path = self._fixture(root, include="false")
            with self.assertRaisesRegex(ValueError, "No rows marked"):
                build_edit_plan(root, csv_path, "source.mp4", "voice.wav", "vi.srt", "long")

    def test_rejects_source_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csv_path = self._fixture(root)
            with self.assertRaisesRegex(ValueError, "escapes"):
                build_edit_plan(root, csv_path, "../source.mp4", "voice.wav", "vi.srt", "long")


if __name__ == "__main__":
    unittest.main()
