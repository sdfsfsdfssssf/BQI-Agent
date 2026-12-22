import tempfile
import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import JobStore, audit_company, execute

class TaskEngineTests(unittest.TestCase):
    def test_system_audit_checks_real_company_charter(self):
        report = audit_company()
        self.assertEqual(report["overall"], "passed")
        self.assertEqual(report["passed"], report["total"])

    def test_enqueue_and_execute_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue("system_audit", {})
            self.assertEqual(job["status"], "queued")
            store.finish(job["id"], execute(job))
            saved = store.get(job["id"])
            self.assertEqual(saved["status"], "completed")
            self.assertEqual(saved["result"]["overall"], "passed")

    def test_unknown_task_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            with self.assertRaises(ValueError):
                store.enqueue("publish_to_tiktok", {})

if __name__ == "__main__":
    unittest.main()
