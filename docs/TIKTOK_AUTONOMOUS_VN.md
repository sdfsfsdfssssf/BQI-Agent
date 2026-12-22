# BQI.P11 TikTok Vietnam — implementation plan

## Locked configuration

- One TikTok account only.
- Market and language: Vietnam / Vietnamese.
- Topic discovery: automatic; do not hard-code one niche. Score opportunities using demand signals, competition, audience fit, repeatability, monetization fit, production cost and rights/safety risk.
- Publishing preference: full automation where TikTok officially permits it. Never use browser-bot login, session-cookie scraping, private endpoints, CAPTCHA bypass or other access-control circumvention.
- Runtime target: low-cost first. GitHub Actions schedules are suitable for periodic research jobs, not a 24/7 server.

## Existing project preservation

This feature is isolated from the existing YouTube/Douyin pipeline. It does not modify `config.json`, existing workflows, upload ledger, YouTube OAuth, Douyin source policy or current production behavior. TikTok work lives under `tiktok/` and is developed on branch `feature/tiktok-vn-single-account`.

## Product loop

1. Discover public Vietnam-market topic and product-demand signals.
2. Normalize and deduplicate signals; record source, timestamp and evidence.
3. Score candidate topics. Reject topics with weak evidence, high saturation, poor audience fit, unclear rights or risky claims.
4. Select one topic and build a Vietnamese content brief.
5. Generate an original script, shot list, narration, caption and disclosure labels.
6. Render a vertical 9:16 video from owned, licensed or original assets only.
7. Run automated QC: audio/video integrity, duration, aspect ratio, subtitle/caption checks, factual claims, duplication and policy checks.
8. Read account analytics through authorized TikTok APIs when the creator grants the required scopes.
9. Learn from watch time, completion, shares, saves, comments, profile visits and conversions where the API exposes them.
10. Prepare monetization experiments: TikTok Shop affiliate (only if the account is eligible and the creator joins), brand leads, or own digital product. Track clicks and confirmed sales separately; never infer revenue from views.

## Publishing constraint — not optional

TikTok's Content Posting API supports Direct Post, but it is not an unrestricted silent autoposter:
- the creator must authorize the app and grant `video.publish`;
- before each Direct Post, the app must query current creator info and present the account, privacy choices and interaction settings;
- the creator must explicitly consent to send that post;
- an unaudited client is restricted to private viewing;
- the app needs Content Posting API enabled, Direct Post enabled and TikTok's audit approval to publish publicly;
- TikTok's guidelines say API clients should serve authentic creators broadly and do not accept a utility made only to upload to accounts the developer/team manages.

Therefore the system can automate research, content production, QC, analytics and monetization analysis. Publishing can become automatic only to the extent TikTok approves the app and the authorized flow permits. Until then, it must prepare a ready-to-post draft and stop at the official consent/publishing step. Do not promise unattended public posting before approval.

## Vietnam monetization strategy

Do not assume Creator Rewards pays Vietnamese accounts. Treat TikTok Shop affiliate, disclosed brand partnerships and own digital products/services as candidate revenue channels, subject to the account's actual eligibility, current TikTok rules, and required commercial-content disclosures. The system must verify eligibility inside the account before modeling revenue. No revenue is guaranteed.

## Security and compliance

- Store OAuth tokens only in GitHub Actions secrets or a proper secret manager; never commit tokens.
- Use least-privilege scopes and one account authorization.
- Respect TikTok rate limits and posting caps; back off on 429/5xx.
- Do not scrape private account data or use undocumented endpoints.
- Do not copy arbitrary videos from other platforms. Use original, licensed or creator-authorized media.
- Mark AI-generated/synthetic media when TikTok policy or local law requires it.
- Add affiliate/sponsored disclosures where required.
- Do not auto-send unsolicited DMs, spam comments, buy followers or fake engagement.
- Do not spend on ads, buy inventory, sign contracts, issue refunds or make binding commitments autonomously.
- Use idempotency keys and a post ledger to prevent duplicate uploads.
- On uncertain post status, reconcile before retrying.

## Milestones and release gates

### M0 — configuration and architecture
- Locked single-account/Vietnam/auto-topic settings.
- Isolated feature branch and documentation.
- No changes to existing YouTube pipeline.

### M1 — trend research MVP
- Collect only permitted public trend signals.
- Store provenance and timestamp.
- Rank topics and produce a daily Vietnamese brief.
- Tests for deduplication, stale signals, scoring and excluded topics.

### M2 — original content factory
- Generate script, narration and 9:16 render.
- Rights/provenance manifest required for every asset.
- Automated QC and duplicate detection.

### M3 — authorized TikTok connection
- TikTok Developer app, Login Kit and approved read scopes.
- OAuth flow and secure token storage.
- Read account/video analytics only after explicit account authorization.

### M4 — publishing integration
- Content Posting API + Direct Post + `video.publish`.
- Implement creator-info/export-consent step exactly as TikTok specifies.
- Public publishing remains blocked until TikTok audit approval.
- End-to-end test on the owner's account; verify status before marking posted.

### M5 — monetization optimization
- Verify available Vietnam account monetization features.
- Affiliate/product/brand tracking with explicit disclosures.
- Revenue dashboard based on confirmed transactions, not estimated views.

## Current status

Architecture and configuration are recorded. No TikTok account has been connected, no OAuth permission has been granted, no TikTok Developer app audit has been approved, and no video has been published. Those are external prerequisites; this branch must not claim they are complete.
