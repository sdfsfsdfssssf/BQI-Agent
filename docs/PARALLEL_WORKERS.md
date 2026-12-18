# BQI.P11 parallel worker runtime

## What is implemented

`bqi_agent.worker_pool.execute_task_graph` is a bounded, dependency-aware
thread worker executor. It supports independent tasks in parallel, explicit
DAG dependencies, retry limits, per-task status/attempt/error/timestamps,
failure isolation, descendant skipping and progress callbacks.

Example:

```python
from bqi_agent.worker_pool import Task, execute_task_graph

report = execute_task_graph([
    Task("discover", discover_douyin_trends, max_retries=1),
    Task("prepare_review", build_review_queue, max_retries=1),
    Task("transcribe", transcribe_source, depends_on=("prepare_review",)),
    Task("translate", translate_transcript, depends_on=("transcribe",)),
], max_workers=3, on_update=publish_worker_event)
```

## Important integration boundary

This runtime is an execution primitive, not a claim that the existing
`run_pipeline()` has already been split into independently callable worker
tasks. The current Control Tower still invokes the legacy pipeline as one
background thread. Do not display these task states as live dashboard agents
until real task adapters are wired to source intake, ASR, translation, voice,
render and QC. Do not parallelize writes to the same output path; each task
must receive a run-scoped workspace and unique artifact paths.

## Failure semantics

- A task starts only after all dependencies succeed.
- Independent branches continue after another branch fails.
- A failed dependency causes descendants to be marked `skipped`.
- Retries are bounded by `max_retries`; no unbounded retry loops.
- Monitoring callback errors are isolated from production task execution.
- The executor returns `completed` only if every task succeeds; otherwise
  `partial_failure`.
