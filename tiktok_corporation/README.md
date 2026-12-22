# BQI.P11 Autonomous Media Corporation

A separate TikTok-focused corporate control tower, isolated from the legacy YouTube service.

## Current implementation
- Executive board and department charter in `company.json`.
- Cyberpunk dashboard served by Python standard library.
- SQLite task queue and background worker.
- Deterministic task handlers: `system_audit`, `department_report`.
- Read-only APIs: `GET /api/company`, `GET /api/agents`, `GET /api/jobs`, `GET /health`.
- Protected task creation: `POST /api/jobs` requires `Authorization: Bearer <BQI_ADMIN_TOKEN>`.
- `HEAD /health` supported for Render health checks.

## Run locally
```bash
python -m unittest discover -s tests -v
python server.py
```

## Render deployment
- Root directory: `tiktok_corporation`
- Runtime: Python
- Build command: `python -m compileall .`
- Start command: `python server.py`
- Health check: `/health`
- Branch: `feature/bqi-tiktok-autonomous-corporation`
- Configure a strong `BQI_ADMIN_TOKEN` environment variable in Render before enabling task creation.

## Important limitations
The worker currently runs deterministic internal checks and department reports. It is not yet an LLM-powered autonomous employee. Trend research, content generation, video editing, TikTok OAuth/publishing and monetization integrations are not connected.

The default SQLite database path is `/tmp/bqi_tiktok_jobs.sqlite3`. Render Free storage is ephemeral; jobs may be lost on restart or redeploy. Configure a persistent database before relying on durable scheduling.

No unlicensed republication, unapproved spend, fabricated metrics or unauthorized public publishing.
