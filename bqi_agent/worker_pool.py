from __future__ import annotations

"""Dependency-aware, bounded parallel task executor for BQI.P11.

Tasks with no unmet dependencies run concurrently. Failed tasks are retried up
to their configured limit; descendants are skipped, while independent branches
continue. This module deliberately does not claim that the existing monolithic
media pipeline has been decomposed into these tasks yet.
"""
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic
from typing import Any, Callable, Iterable


@dataclass(frozen=True)
class Task:
    task_id: str
    run: Callable[[], Any]
    depends_on: tuple[str, ...] = ()
    max_retries: int = 0


@dataclass
class TaskRecord:
    task_id: str
    status: str = "queued"
    attempts: int = 0
    result: Any = None
    error: str | None = None
    started_at: float | None = None
    finished_at: float | None = None


@dataclass
class ExecutionReport:
    status: str
    tasks: dict[str, TaskRecord]
    started_at: float
    finished_at: float

    @property
    def succeeded(self) -> bool:
        return self.status == "completed"


def _validate(tasks: Iterable[Task]) -> dict[str, Task]:
    items = list(tasks)
    by_id = {task.task_id: task for task in items}
    if len(by_id) != len(items):
        raise ValueError("task_id values must be unique")
    for task in items:
        if not task.task_id.strip():
            raise ValueError("task_id must not be empty")
        if task.max_retries < 0:
            raise ValueError(f"{task.task_id}: max_retries must be >= 0")
        missing = set(task.depends_on) - by_id.keys()
        if missing:
            raise ValueError(f"{task.task_id}: unknown dependencies: {sorted(missing)}")
        if task.task_id in task.depends_on:
            raise ValueError(f"{task.task_id}: task cannot depend on itself")

    # Detect cycles before starting any user task.
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(task_id: str) -> None:
        if task_id in visiting:
            raise ValueError("task dependency graph contains a cycle")
        if task_id in visited:
            return
        visiting.add(task_id)
        for dependency in by_id[task_id].depends_on:
            visit(dependency)
        visiting.remove(task_id)
        visited.add(task_id)

    for task_id in by_id:
        visit(task_id)
    return by_id


def execute_task_graph(
    tasks: Iterable[Task],
    *,
    max_workers: int = 4,
    on_update: Callable[[TaskRecord], None] | None = None,
) -> ExecutionReport:
    """Execute a DAG concurrently and return an auditable per-task report.

    A failed branch does not cancel unrelated work. A task is skipped only if
    one of its declared dependencies did not succeed. Callback exceptions are
    isolated from task execution so monitoring cannot break production work.
    """
    if max_workers < 1:
        raise ValueError("max_workers must be >= 1")
    by_id = _validate(tasks)
    records = {key: TaskRecord(task_id=key) for key in by_id}
    started = monotonic()
    callback_lock = Lock()

    def publish(record: TaskRecord) -> None:
        if on_update is None:
            return
        # Provide a detached record to avoid observers mutating executor state.
        snapshot = TaskRecord(**vars(record))
        try:
            with callback_lock:
                on_update(snapshot)
        except Exception:
            pass

    def invoke(task: Task, record: TaskRecord) -> Any:
        last_error: Exception | None = None
        for attempt in range(task.max_retries + 1):
            record.attempts = attempt + 1
            record.status = "running"
            record.started_at = monotonic()
            publish(record)
            try:
                value = task.run()
                record.result = value
                record.status = "succeeded"
                record.finished_at = monotonic()
                publish(record)
                return value
            except Exception as exc:  # task boundary: record and retry
                last_error = exc
                record.error = f"{type(exc).__name__}: {exc}"
                if attempt < task.max_retries:
                    record.status = "retrying"
                    publish(record)
        record.status = "failed"
        record.finished_at = monotonic()
        publish(record)
        assert last_error is not None
        raise last_error

    pending: set[str] = set(by_id)
    futures: dict[Future, str] = {}
    with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="bqi-worker") as pool:
        while pending or futures:
            changed = False
            for task_id in list(pending):
                task = by_id[task_id]
                dependency_states = [records[name].status for name in task.depends_on]
                if any(state in {"failed", "skipped"} for state in dependency_states):
                    record = records[task_id]
                    record.status = "skipped"
                    record.error = "dependency_failed"
                    record.finished_at = monotonic()
                    publish(record)
                    pending.remove(task_id)
                    changed = True
                elif all(state == "succeeded" for state in dependency_states) and len(futures) < max_workers:
                    pending.remove(task_id)
                    future = pool.submit(invoke, task, records[task_id])
                    futures[future] = task_id
                    changed = True

            if futures:
                done, _ = wait(futures, return_when=FIRST_COMPLETED)
                for future in done:
                    task_id = futures.pop(future)
                    try:
                        future.result()
                    except Exception:
                        # The record already contains the terminal failure.
                        pass
                continue
            if pending and not changed:
                raise RuntimeError("task graph made no progress; dependency state is inconsistent")

    finished = monotonic()
    status = "completed" if all(r.status == "succeeded" for r in records.values()) else "partial_failure"
    return ExecutionReport(status, records, started, finished)
