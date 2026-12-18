import threading
import time
import unittest

from bqi_agent.worker_pool import Task, execute_task_graph


class WorkerPoolTests(unittest.TestCase):
    def test_independent_tasks_execute_concurrently(self):
        barrier = threading.Barrier(3)
        active = 0
        peak = 0
        lock = threading.Lock()

        def work(value):
            def run():
                nonlocal active, peak
                with lock:
                    active += 1
                    peak = max(peak, active)
                barrier.wait(timeout=2)
                with lock:
                    active -= 1
                return value
            return run

        report = execute_task_graph(
            [Task("a", work("A")), Task("b", work("B")), Task("c", work("C"))],
            max_workers=3,
        )
        self.assertEqual(report.status, "completed")
        self.assertGreaterEqual(peak, 3)
        self.assertEqual({r.result for r in report.tasks.values()}, {"A", "B", "C"})

    def test_dependency_waits_for_parent_and_receives_result_via_shared_state(self):
        state = []
        report = execute_task_graph([
            Task("source", lambda: state.append("source")),
            Task("translate", lambda: state.append("translate"), depends_on=("source",)),
            Task("render", lambda: state.append("render"), depends_on=("translate",)),
        ], max_workers=3)
        self.assertEqual(report.status, "completed")
        self.assertEqual(state, ["source", "translate", "render"])

    def test_failure_retries_and_skips_descendants_but_keeps_other_branch(self):
        attempts = {"bad": 0}
        good = []

        def fail_twice():
            attempts["bad"] += 1
            raise RuntimeError("provider unavailable")

        report = execute_task_graph([
            Task("bad", fail_twice, max_retries=2),
            Task("dependent", lambda: self.fail("must not run"), depends_on=("bad",)),
            Task("independent", lambda: good.append("done")),
        ], max_workers=2)
        self.assertEqual(report.status, "partial_failure")
        self.assertEqual(attempts["bad"], 3)
        self.assertEqual(report.tasks["bad"].status, "failed")
        self.assertEqual(report.tasks["dependent"].status, "skipped")
        self.assertEqual(good, ["done"])

    def test_cycle_is_rejected_before_any_task_runs(self):
        called = []
        with self.assertRaisesRegex(ValueError, "cycle"):
            execute_task_graph([
                Task("a", lambda: called.append("a"), depends_on=("b",)),
                Task("b", lambda: called.append("b"), depends_on=("a",)),
            ])
        self.assertEqual(called, [])

    def test_duplicate_and_missing_dependencies_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            execute_task_graph([Task("x", lambda: None), Task("x", lambda: None)])
        with self.assertRaisesRegex(ValueError, "unknown dependencies"):
            execute_task_graph([Task("x", lambda: None, depends_on=("missing",))])

    def test_callback_failure_does_not_break_tasks(self):
        report = execute_task_graph(
            [Task("ok", lambda: 7)],
            on_update=lambda _record: (_ for _ in ()).throw(RuntimeError("monitor offline")),
        )
        self.assertEqual(report.tasks["ok"].result, 7)


if __name__ == "__main__":
    unittest.main()
