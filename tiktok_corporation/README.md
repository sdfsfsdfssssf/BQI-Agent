# BQI.P11 Autonomous Media Corporation

A separate TikTok-focused corporate control tower, isolated from the legacy YouTube pipeline.

## Current implementation
- Executive board and department charter in `company.json`.
- Read-only cyberpunk dashboard served by Python standard library.
- `/api/company` exposes the organization charter.
- `/health` provides a health check.
- Explicitly reports agents, jobs, posts and revenue as zero until real integrations verify them.

## Run
```bash
python server.py
```
Open http://localhost:8080.

## Deployment
Use a separate Render web service with:
- Root directory: `tiktok_corporation`
- Runtime: Python
- Build command: (empty)
- Start command: `python server.py`
- Health check path: `/health`
- Branch: `feature/bqi-tiktok-autonomous-corporation`

Do not reuse the existing YouTube Control Tower service.

## Corporate departments
CEO, COO, CTO, CCO, CRO, CMO, CFO, CLO and CQO oversee research, rights, editorial, production, technology, QA, growth, finance and operations.

## Not yet connected
This first release is an organization/control-tower shell, not a live multi-agent execution engine. AI model credentials, persistent task queue, licensed source feeds, TikTok OAuth/API approval, monetization connectors and background workers are not configured. Never represent these as active until a real integration is connected and tested.

No automatic spend, public publishing, contract acceptance, or rights approval is enabled.
