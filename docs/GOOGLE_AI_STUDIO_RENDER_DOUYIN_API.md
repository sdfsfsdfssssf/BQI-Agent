# Google AI Studio ↔ Render ↔ Douyin API integration

## Decision

Use Google AI Studio Build as the BQI.P11 UI and AI orchestration layer. Use the existing Render web service as the server-side integration boundary. The browser must never call DataXAPI directly and must never receive the DataXAPI key.

This is an integration contract and implementation blueprint. It does not claim the Render service has been changed or deployed; the current repository is BQI-Agent, and the actual AI Studio app/Render service source must be connected before deployment.

## Architecture

Google AI Studio React UI
  -> authenticated HTTPS request
Render BQI.P11 API
  -> job database / queue
  -> DataXAPI Douyin media resolver (optional provider)
  -> validated media download and storage
  -> existing BQI-Agent intake / rights / QC workflow

Use a Render Web Service for the public API. For longer downloads and processing, enqueue a job and let a Background Worker process it. Persist job metadata in Postgres; store large media in object storage (recommended) or an appropriately configured persistent disk. Render's default filesystem is ephemeral; do not assume downloaded files survive restart/deploy.

## API contract (v1)

Base URL: existing BQI.P11 Render service URL, supplied as `VITE_BQI_API_BASE_URL` or equivalent public app configuration. Do not hardcode the DataXAPI host in the browser.

### Authentication

All non-health endpoints require a BQI user session/JWT or a server-issued app token. Validate authorization on every request, enforce per-user rate limits and quotas, and use HTTPS. Do not use a static shared secret in frontend code. If the current app has no authentication, add authentication before enabling paid media resolution.

### Endpoints

- `GET /api/v1/health` — public health check; no secrets or provider details.
- `POST /api/v1/douyin/resolve` — validate link, create a job, return `202 Accepted`.
- `GET /api/v1/jobs/{job_id}` — job state and progress.
- `GET /api/v1/library/douyin` — list completed media records for the authenticated user.
- `POST /api/v1/jobs/{job_id}/cancel` — cancel a queued/running job where possible.

### Resolve request

```json
{
  "source_url": "https://v.douyin.com/...",
  "intent": "internal_review",
  "rights": {
    "download_authorized": true,
    "authorization_basis": "Creator supplied the file/link and written permission reference PERM-123",
    "reuse_authorized": false,
    "permission_reference": "PERM-123"
  },
  "target_quality": "best"
}
```

Allowed `intent`: `internal_review` or `production`.
- `internal_review`: only where the operator is authorized to download for internal review; never publish. Keep reuse rights unverified.
- `production`: require explicit documented download, editing and republication rights before processing into publishable production.

A user checkbox alone is not proof. Store the evidence reference and require human rights review before publication.

### Resolve response

```json
{
  "job_id": "job_01...",
  "status": "queued",
  "progress": 0,
  "message": "Đã nhận link Douyin; đang kiểm tra nguồn và quyền truy cập."
}
```

### Job response

```json
{
  "job_id": "job_01...",
  "status": "completed",
  "stage": "ready_for_review",
  "progress": 100,
  "source": {
    "platform": "douyin",
    "video_id": "..."
  },
  "media": {
    "asset_id": "asset_01...",
    "preview_url": "short-lived-authenticated-url",
    "download_url": "short-lived-authenticated-url",
    "mime_type": "video/mp4",
    "size_bytes": 12345678,
    "sha256": "..."
  },
  "rights": {
    "download_authorized": true,
    "reuse_status": "unverified",
    "publication_allowed": false
  },
  "next_action": "human_review"
}
```

Status values: `queued`, `validating`, `checking_rights`, `resolving`, `downloading`, `verifying`, `completed`, `failed`, `cancelled`.
Never expose a provider-signed media URL directly to the browser or persist it as a durable URL. Return a short-lived URL from BQI storage after download and validation.

## Provider adapter

Server-side environment:
- `DOUYIN_MEDIA_PROVIDER=disabled` by default; set to `dataxapi` only after acceptance tests.
- `DATAXAPI_API_KEY` secret.
- `DOUYIN_MEDIA_API_TIMEOUT_SECONDS=30`.
- `DOUYIN_MEDIA_MAX_BYTES=2000000000`.

DataXAPI documented call:
`GET https://api.dataxapi.com/v1/douyin/videos/media/get?id=<VIDEO_ID>`
Header:
`Authorization: Bearer <DATAXAPI_API_KEY>`

The provider accepts exactly one of `id` or `url`; use the numeric ID when reliably extracted, otherwise pass the user-provided share URL. Read the returned `data.item` schema from the current provider docs and map only allow-listed media variants and metadata. Check `expires_at`; re-resolve rather than reusing an expired signed URL.

Do not assume that a provider-returned media URL grants rights to download or republish. Do not use undocumented endpoints, bypass login walls, anti-bot, CAPTCHA, DRM, region restrictions or rate limits. If the provider refuses access, mark the job failed with a clear reason; do not silently try bypass techniques.

## Google AI Studio integration

In the AI Studio Build app:
1. Configure `BQI_API_BASE_URL` as a server-side environment variable where possible. For a browser-only call, the base URL is public, but the user token must be obtained through the app's authentication flow.
2. Add a typed API client in the server-side Node runtime (preferred) or frontend with authenticated requests to the BQI API. Do not put `DATAXAPI_API_KEY` in AI Studio Secrets if the request can instead be proxied by Render; keep provider credentials only in Render.
3. UI: Douyin intake page with (a) auto-discovery queue and (b) manual share-link input. Both create the same backend job.
4. Poll `GET /jobs/{id}` every 2–4 seconds while active, stop on terminal state, and display stage, percent, error, thumbnail and preview.
5. Show rights status distinctly: `download permitted`, `reuse not verified`, `approved for production`. Do not equate public visibility with permission.
6. Provide retry/cancel actions and an activity log. Do not auto-publish.

For AI-driven automatic discovery, the research agent may find public Douyin candidate URLs and create intake proposals. It must not automatically mark rights as approved. A candidate enters download only after the required evidence and review policy pass.

## Suggested UI layout

- Header: Douyin Source Center.
- Tabs: Auto Discovery / Paste Link / Download Queue / Media Library.
- Each queue row: source link, creator/title if available, stage, progress, size, quality, rights badge, error and actions.
- Detail drawer: preview, metadata, SHA-256, source provenance, rights evidence, human review.
- Global settings: provider enabled/disabled, daily quota, max file size, retention window. Never display secret values.

## Storage and reliability

- Store job and asset metadata in Postgres.
- Use object storage for media files; use Render persistent disk only for a single-instance MVP. Render's default filesystem is ephemeral.
- Use a queue/background worker for downloads; do not hold the browser request open while a video downloads.
- Make job creation idempotent for the same user + source ID within a short deduplication window.
- Enforce max file size, MIME/container verification, SHA-256, timeouts, concurrency limits and per-user quotas.
- Delete temporary files on failure and apply a retention policy to source media.
- Avoid logging raw share text if it contains user-specific information; never log authorization headers, API keys or signed media URLs.

## Acceptance tests

1. Health endpoint responds without exposing environment variables.
2. Unauthenticated resolve/list/job requests return 401/403.
3. Invalid, non-HTTPS, non-Douyin and lookalike URLs are rejected.
4. Valid request returns 202 quickly and a job ID.
5. Job state progresses and terminates; failure is visible.
6. Missing provider key or disabled provider returns a safe configuration error.
7. Mocked provider success maps the current provider response to a normalized media object.
8. Mismatched video ID, unsupported media URL host, invalid content type, oversized file and invalid MP4 are rejected.
9. Expired provider URL is refreshed, not reused.
10. Rights evidence absent/unapproved blocks production reuse; public availability never sets rights approved.
11. User A cannot access User B's job or asset.
12. No API key or signed provider URL appears in browser bundles, API responses, logs or artifacts.
13. Existing BQI-Agent tests and manual publish approval remain green.

## Deployment sequence

1. Identify the exact Render service that hosts the current BQI.P11 app/API and its source repository.
2. Add the backend routes and worker to that service/repository, preserving existing routes and database schema.
3. Deploy with provider disabled; run health/auth/input tests.
4. Add `DATAXAPI_API_KEY` as a Render secret only after account/terms/billing review.
5. Test one creator-owned or explicitly licensed sample using a mocked provider first, then a real provider call.
6. Enable the provider behind a feature flag for a small pilot.
7. Connect AI Studio UI to the deployed API base URL and test both auto-discovery and manual link flows.

## References

- Google AI Studio Build full-stack apps, server runtime and secrets: https://ai.google.dev/gemini-api/docs/aistudio-build-mode
- DataXAPI Douyin media endpoint: https://dataxapi.com/apis/douyin/videos/media/get/
- Render web services: https://render.com/docs/web-services
- Render environment variables: https://render.com/docs/environment-variables
- Render persistent disks and ephemeral filesystem: https://render.com/docs/disks
