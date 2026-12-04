import json
import tempfile
import unittest
from pathlib import Path

from bqi_agent.upload_ledger import (
    find_entry, load_ledger, record_entry, save_ledger, source_key,
)


class UploadLedgerTests(unittest.TestCase):
    def test_source_key_prefers_platform_and_video_id(self):
        key = source_key({"source_url": "https://www.douyin.com/video/123"}, {
            "source_video_metadata": {"platform": "Douyin", "video_id": "123"}
        })
        self.assertEqual(key, "douyin:123")

    def test_source_key_falls_back_to_source_url(self):
        key = source_key({"source_url": "https://www.douyin.com/video/123"}, {})
        self.assertEqual(key, "https://www.douyin.com/video/123")

    def test_round_trip_persists_separate_formats(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ledger.json"
            ledger = load_ledger(path)
            record_entry(ledger, "douyin:123", "long", "uploaded", "vid1",
                         source_url="https://www.douyin.com/video/123")
            record_entry(ledger, "douyin:123", "short", "uploading",
                         source_url="https://www.douyin.com/video/123")
            save_ledger(ledger, path)
            restored = load_ledger(path)
            self.assertEqual(find_entry(restored, "douyin:123", "long")["video_id"], "vid1")
            self.assertEqual(find_entry(restored, "douyin:123", "short")["status"], "uploading")
            self.assertEqual(find_entry(restored, "douyin:123", "long")["source_url"],
                             "https://www.douyin.com/video/123")

    def test_uploaded_entry_requires_video_id(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ledger.json"
            path.write_text(json.dumps({"version": 1, "entries": [{
                "source_key": "douyin:123", "format": "long", "status": "uploaded"
            }]}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_ledger(path)

    def test_duplicate_source_format_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ledger.json"
            entry = {"source_key": "douyin:123", "format": "long", "status": "uploading"}
            path.write_text(json.dumps({"version": 1, "entries": [entry, entry]}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_ledger(path)

    def test_save_rejects_invalid_state_without_corrupting_previous_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ledger.json"
            valid = load_ledger(path)
            record_entry(valid, "douyin:123", "long", "uploaded", "vid123")
            save_ledger(valid, path)
            before = path.read_text(encoding="utf-8")
            invalid = {"version": 1, "entries": [{
                "source_key": "douyin:456", "format": "short", "status": "uploaded"
            }]}
            with self.assertRaises(ValueError):
                save_ledger(invalid, path)
            self.assertEqual(path.read_text(encoding="utf-8"), before)

    def test_invalid_ledger_schema_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ledger.json"
            path.write_text(json.dumps({"version": 2, "entries": []}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_ledger(path)


if __name__ == "__main__":
    unittest.main()
