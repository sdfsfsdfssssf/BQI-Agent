# Douyin media API integration plan

Status: design approved for implementation planning; provider is not enabled until a key is configured and a controlled test passes.

## Goal

Add an optional, replaceable API resolver for Douyin media that accepts a public Douyin share URL or video ID, resolves a short-lived media URL, and passes the media into the existing source-ingestion pipeline. This is an ingestion aid, not a rights grant.

## Current BQI-Agent baseline

The repository already has:
- Douyin-only discovery in `bqi_agent/douyin_discovery.py`.
- A source downloader in `bqi_agent/source_downloader.py` with public yt-dlp, anonymous public-page retry, Social Media Toolkit and normal public downloader UI fallback paths.
- A rights evidence gate in `bqi_agent/source_downloader.py` and asset-level review in `bqi_agent/rights.py`.
- SHA-256 manifests, source metadata, visual review and a no-auto-publish policy.

Do not replace these controls or introduce a parallel bypass path.

## Provider recommendation

Primary candidate for a limited proof of concept: DataXAPI Douyin media endpoint.

- Endpoint: `GET https://api.dataxapi.com/v1/douyin/videos/media/get`
- Authentication: `Authorization: Bearer $DATAXAPI_API_KEY`
- Input: one of `id` (numeric Douyin video ID) or `url` (public Douyin share/video URL).
- Response: `data.item` media object; may include video variants, cover, audio, and expiry metadata.
- Published price observed during research: USD 0.002 per successful call; verify current billing in the provider console before enabling.
- Documentation: https://dataxapi.com/apis/douyin/videos/media/get

The provider is third-party, not an official Douyin API. It must remain optional and must not be represented as endorsed by Douyin. Evaluate terms, privacy, retention, data location, support, rate limits and billing before production use.

Alternative providers for later evaluation:
- TikHub: https://docs.tikhub.com/ (share-link lookup and high-quality media endpoints; verify exact current plan and endpoint permissions).
- EasyDown: https://docs.easydown.org/en/api/douyin (documented Douyin endpoint catalogue; verify current plan and terms).

Official platform reference: https://developer.open-douyin.com/ . Official user-authorized APIs are the preferred route for content owned by an account that has granted the app the required scopes. They are not a general-purpose public-video downloader.

## Required pipeline design

1. Intake: accept only an HTTPS Douyin URL or numeric Douyin video ID. Validate the hostname against the existing strict allow-list; reject lookalike domains, credentials, custom ports and non-Douyin URLs.
2. Rights gate: before any third-party resolution or media download, require explicit evidence that the operator is authorized to download the source. For production reuse, separately require documented permission for editing and republication. A public URL, a downloadable URL, or a provider response is not proof of permission.
3. Resolve: call the provider server-side using `DATAXAPI_API_KEY` from Render/GitHub Actions secrets. Never place the key in source code, browser JavaScript, logs, task payloads, artifacts or client-visible configuration.
4. Validate response: require a successful response, expected Douyin video ID when returned, a recognized media URL, allowed HTTPS media host, and a supported media type. Reject private/deleted/unavailable posts and mismatched IDs. Do not follow arbitrary response URLs.
5. Download: stream to a temporary file with a strict maximum size and timeout; verify HTTP status, content type, MP4/container signature, non-zero size and SHA-256. Never persist the provider's signed URL as a durable asset URL.
6. Expiry: treat returned media URLs as short-lived. Store expiry timestamp and provider reference only; re-resolve when needed rather than retrying an expired URL.
7. Provenance: record provider name, request timestamp, source URL/ID, response status, media quality, file size, SHA-256, rights evidence reference and operator review. Do not store API secrets or full authorization headers.
8. Review: keep `human_visual_reviewed=false` until a person checks the footage. Keep rights state unverified until the rights reviewer approves it.
9. Handoff: pass only the verified local media file and provenance manifest into the existing transcript/translation/voice/edit/QC pipeline.
10. Publication: preserve the existing explicit manual approval. No automatic public upload.

## Configuration

Add only to the server environment/secrets store:

- `DOUYIN_MEDIA_PROVIDER=dataxapi` (default should remain `disabled` until explicitly enabled).
- `DATAXAPI_API_KEY` (secret; do not expose to frontend or logs).
- `DOUYIN_MEDIA_API_TIMEOUT_SECONDS=30`.
- `DOUYIN_MEDIA_MAX_BYTES=2000000000`.

If the key is absent, provider disabled, quota exhausted or provider unavailable, fail closed with a clear status and leave the existing approved ingestion routes unchanged. Do not silently switch to a different third-party provider.

## API adapter interface

Implement a provider-neutral interface, e.g. `resolve_douyin_media(source_url: str, source_video_id: str | None) -> ResolvedMedia`.

The normalized result should contain:
- `provider`
- `source_video_id`
- `media_url` (ephemeral; never persisted to logs)
- `media_type`
- `quality_label` (if supplied)
- `expires_at` (if supplied)
- `provider_request_id` (if supplied)
- `metadata` (allow-listed fields only)

Keep the provider-specific HTTP client in a separate module such as `bqi_agent/providers/dataxapi.py`. The source downloader remains responsible for rights gating, file validation, hashing and manifest generation.

## Acceptance tests

- Valid authorized Douyin URL + mocked successful provider response downloads a valid test MP4 and records provenance.
- Numeric ID mismatch is rejected.
- Non-Douyin URL, HTTP media URL, private/deleted/unavailable response, unsupported media type and arbitrary CDN host are rejected.
- Missing API key leaves provider disabled and does not crash unrelated workflows.
- Expired signed URL triggers a fresh resolve; it is never reused.
- Provider errors, timeout, 429 and quota exhaustion are visible in job status and do not trigger hidden scraping/bypass fallbacks.
- Secrets are absent from logs, artifacts, UI payloads and manifests.
- Rights evidence missing or unapproved blocks production download/reuse; internal review remains clearly non-publishable.
- Existing tests and the existing manual publication gate remain green.

## Rollout

1. Review DataXAPI terms and create an account only if acceptable.
2. Add the key as a Render secret and GitHub Actions secret; do not commit it.
3. Implement the adapter and mocked tests on a feature branch.
4. Run tests without real provider calls.
5. Perform one operator-authorized test using a creator-owned or explicitly licensed sample.
6. Confirm returned file identity, format, expiry behavior, billing and provenance.
7. Enable the provider for a small allow-listed pilot; keep it off by default until acceptance tests pass.

## Research notes

The research found no official general-purpose endpoint for downloading arbitrary public Douyin videos. Official Open Platform capabilities are scoped to authorized accounts and permissions. Third-party resolver APIs can return media URLs, but technical access does not grant copyright, likeness, music or redistribution rights.

References:
- https://developer.open-douyin.com/
- https://dataxapi.com/apis/douyin/videos/media/get
- https://docs.tikhub.com/
- https://docs.easydown.org/en/api/douyin
