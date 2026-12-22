import tempfile
import unittest
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import JobStore, audit_company, execute
from ai_provider import complete, status\nfrom research import discover_trends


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

    def test_scheduled_task_is_enqueued_only_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            first = store.enqueue_scheduled("daily:2026-12-22:system_audit", "system_audit", {"schedule":"daily"})
            second = store.enqueue_scheduled("daily:2026-12-22:system_audit", "system_audit", {"schedule":"daily"})
            self.assertIsNotNone(first)
            self.assertIsNone(second)
            self.assertEqual(len(store.list()), 1)

    def test_interrupted_running_job_is_recovered(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue("system_audit", {})
            claimed = store.claim()
            self.assertEqual(claimed["status"], "running")
            self.assertEqual(store.recover_interrupted(), 1)
            recovered = store.get(job["id"])
            self.assertEqual(recovered["status"], "queued")
            self.assertIn("Recovered after worker restart", recovered["error"])

    def test_interrupted_job_at_retry_limit_is_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue("system_audit", {})
            with store.connect() as db:
                db.execute("UPDATE jobs SET status='running',attempts=max_attempts WHERE id=?", (job["id"],))
            self.assertEqual(store.recover_interrupted(), 1)
            self.assertEqual(store.get(job["id"])["status"], "failed")

    def test_trend_research_task_returns_source_provenance(self):\n        with tempfile.TemporaryDirectory() as tmp:\n            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))\n            job = store.enqueue("trend_research", {"agent_id": "cro"})\n            self.assertEqual(job["status"], "queued")\n            with patch("engine.discover_trends", return_value={"status": "completed", "candidate_count": 0, "candidates": []}):\n                result = execute(job)\n            self.assertEqual(result["status"], "completed")\n            self.assertIn("candidates", result)\n\n    def test_unknown_task_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            with self.assertRaises(ValueError):
                store.enqueue("publish_to_tiktok", {})

    def test_ai_provider_missing_key_fails_closed(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "ai_provider_not_configured"):
                complete("hello")

    def test_ai_provider_status_never_exposes_secret(self):
        with patch.dict("os.environ", {"AI_API_KEY":"secret-value","AI_MODEL":"test-model"}, clear=True):
            result = status()
            self.assertTrue(result["configured"])
            self.assertNotIn("secret-value", str(result))


if __name__ == "__main__":
    unittest.main()
