# YouTube upload integration (OAuth)

The uploader uses the official YouTube Data API and OAuth refresh-token credentials.
It does not scrape YouTube, bypass access controls, or upload unlicensed third-party videos.

## Dependencies and secrets

Install dependencies from `requirements.txt`. Generate OAuth credentials locally with Google Cloud Console (enable YouTube Data API v3, create OAuth Client ID of type Desktop app, download JSON as `client_secret.json`). Then run:
Secrets, the repository owner must create:

- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN`

Create OAuth credentials in the owner's Google Cloud project, enable YouTube Data API v3,
and authorize the channel owner for the `youtube.upload` scope. Never paste credentials into source code or chat. The connected GitHub integration cannot create these secrets. The helper `python -m scripts.generate_youtube_oauth --client-secrets client_secret.json` opens Google's consent screen and writes the three values to `.env.youtube` locally. Copy them individually into the three GitHub Actions Secrets above; do not upload `.env.youtube` or `client_secret.json`.

## Upload gate

Before an upload, the agent requires:
1. Script status `approved` plus a passed `automated_quality_gate` record.
2. Production manifest `rights_preflight.passed = true`.
3. A video QC JSON report with `passed_preview_technical_qc = true`, including audio.
4. A valid MP4 file.

The default visibility is `private`. Public upload is additionally locked unless the
owner sets `BQI_ALLOW_PUBLIC_UPLOAD=YES` in the trusted runtime environment.

Example:
```bash
python -m bqi_agent.youtube_upload_cli --plan output/plan-YYYY-MM-DD.json \
  --rank 1 --format short --video output/production/idea-01-short/preview-short.mp4
```

A successful API response is required before the manifest is updated as uploaded.

## Daily automatic upload

The daily workflow now invokes `python -m scripts.publish_daily` after the release audit. It skips safely unless both long and short outputs pass every gate and OAuth secrets exist. Private upload is the default. To explicitly permit public uploads, add repository variable `BQI_ALLOW_PUBLIC_UPLOAD=YES` under Settings → Secrets and variables → Actions → Variables. Do not create this variable unless you intend the agent to publish publicly without another prompt.
