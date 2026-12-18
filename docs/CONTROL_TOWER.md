# BQI.P11 Control Tower

The local Control Tower is a lightweight, dependency-free dashboard for the
existing BQI-Agent production pipeline.

## Start

From the repository root:

```bash
python scripts/run_control_tower.py
```

Open http://127.0.0.1:8765 in a browser. Keep the terminal process running.
The server binds to loopback only; it is not an internet-facing service.

## What it does

- Shows the production pipeline state, observed log events, and department roles.
- Starts the existing `bqi_agent.pipeline.run_pipeline` in a background thread.
- Prevents a second run while the current run is active.
- Reports a failed run and its exception rather than claiming success.
- Reports production as blocked unless fresh, separate long and Short MP4 previews exist, both saved technical-QC reports pass, and each manifest identifies a distinct authorized Douyin video ID and SHA-256.
- Does not reuse stale preview files from an earlier run as evidence of current-run success.
- Displays publishing as `not_published` when the pipeline does not enable
  public upload. A successful pipeline execution is not proof that a YouTube
  video was uploaded. A pipeline run is also not considered production-ready
  until both current-run preview formats pass technical QC.

Progress is based on observed pipeline output. It is not a simulated estimate.
If the pipeline does not emit a recognizable stage message, the progress bar
may remain low until execution completes.

## Department map

1. Orchestrator — coordinates the run.
2. Trend Scanner — discovers Douyin trend candidates.
3. Source Auditor — checks source evidence and authorization.
4. Content Analyst — handles content and Vietnamese adaptation.
5. Vietnamese Voice — narration/TTS.
6. Video Engineer — media assembly and rendering.
7. Quality Control — technical and editorial release gates.
8. YouTube Ops — publishing and channel operations.

These are dashboard responsibility lanes around the existing pipeline, not
eight independent hosted AI models. Each lane becomes active only when an
observed pipeline message maps to that stage.

## Required safeguards

- The supported footage source remains Douyin only.
- Release audit independently checks Douyin platform labels, numeric source video IDs, SHA-256 identities, `production_use_approved`, and distinct long/Short source IDs and hashes. A duplicated source cannot pass by merely rendering two different MP4 files.
- A public Douyin URL or successful download is not a reuse license.
- Never mark authorization true without a truthful basis to download, edit,
  and republish the source.
- Do not bypass login, DRM, anti-bot, region, or other access controls.
- Keep public publishing disabled until the existing release gates, OAuth
  configuration, source review, and quality checks have passed.
- The dashboard does not create credentials, run continuously after the
  local process exits, or guarantee successful third-party services.
