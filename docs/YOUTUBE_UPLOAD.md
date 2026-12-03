# YouTube upload integration (OAuth)

The uploader uses the official YouTube Data API and OAuth refresh-token credentials.
It does not scrape YouTube, bypass access controls or upload media unless the release
audit and channel configuration allow it.

## Dependencies and secrets

Create OAuth credentials in the owner's Google Cloud project, enable YouTube Data API v3,
create an OAuth Client ID of type Desktop app, download the JSON as `client_secret.json`,
and authorize the channel owner for the `youtube.upload` scope.

Run locally:
```bash
python -m scripts.generate_youtube_oauth --client-secrets client_secret.json
```

The helper writes values to `.env.youtube`. Copy them individually into GitHub Actions
repository Secrets:
- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN`

Never paste credentials into source code, chat or issues. Do not commit `.env.youtube`
or `client_secret.json`. The connected GitHub integration cannot create these secrets.

## Upload gate

Before upload, the release audit requires:
1. Script status `approved`.
2. Real footage for every scene in both formats.
3. The configured natural-voice provider and a generated voice track.
4. Technical QC passed, including audio and embedded subtitles.
5. A valid non-empty MP4 preview for both long and short formats.
6. All three YouTube OAuth secrets.
7. `publishing.enabled: true` in the project config.

The separate manual copyright-confirmation gate has been disabled by owner configuration.
The pipeline may retain provider/license metadata, but it does not certify ownership,
permission, likeness/property/trademark clearance or legal compliance. The owner remains
responsible for ensuring that all assets may lawfully be used.

Public upload is additionally locked unless the owner sets repository variable
`BQI_ALLOW_PUBLIC_UPLOAD=YES`. Do not set this variable unless public publishing is
intended. The default visibility is private.

## Daily automatic upload

The daily workflow invokes `python -m scripts.publish_daily` only after the release
audit and daily deliverable check pass. It skips safely when either format is missing,
release gates fail, publishing is disabled or OAuth secrets are absent.

Example manual upload adapter:
```bash
python -m bqi_agent.youtube_upload_cli --plan output/plan-YYYY-MM-DD.json \
  --rank 1 --format short --video output/production/idea-01-short/preview-short.mp4
```

A successful YouTube API response is required before the manifest is updated as uploaded.
