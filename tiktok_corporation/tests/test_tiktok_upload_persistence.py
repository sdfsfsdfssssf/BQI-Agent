import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import JobStore


class TikTokUploadPersistenceTests(unittest.TestCase):
    def test_upload_interrupted_on_restart_is_not_requeued_and_keeps_publish_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue("tiktok_upload_draft", {"render_job_id": "render-1"})
            store.claim()
            store.update_result(job["id"], {"publish_id": "v_inbox_file~v2.1", "tiktok_status": "PROCESSING_UPLOAD"})
            store.close() if hasattr(store, "close") else None
            recovered = store.recover_interrupted()
            saved = store.get(job["id"])
            self.assertEqual(recovered, 1)
            self.assertEqual(saved["status"], "failed")
            self.assertEqual(saved["result"]["publish_id"], "v_inbox_file~v2.1")

    def test_duplicate_upload_lookup_checks_full_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            for index in range(105):
                store.enqueue("department_report", {"index": index})
            job = store.enqueue("tiktok_upload_draft", {"render_job_id": "render-old"})
            self.assertEqual(store.find_tiktok_upload_for_render("render-old")["id"], job["id"])


if __tests__