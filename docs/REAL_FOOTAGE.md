# Real footage and media rights

BQI-Agent is being migrated from generated illustrated cards to real stock-video footage.

## Current provider integration

The first provider adapter uses the official Pixabay video API. It searches and downloads real clips, stores the creator, source page, API video ID, license reference, dimensions, duration and local file path in a JSON manifest.

- API documentation: https://pixabay.com/api/docs/
- Content license summary: https://pixabay.com/service/license-summary/
- API key: create a Pixabay account and copy the key shown on the API documentation page.
- Add the key to GitHub Actions as repository secret `PIXABAY_API_KEY`.

Pixabay's API documentation asks applications to show where media comes from, cache results for 24 hours, and avoid systematic mass downloads. The agent should make only a small number of scene-specific searches per daily video and cache results.

## Important distinction

Stock footage is authentic video, but it is not necessarily the original viral video discussed in a trend. Do not download or repost Douyin, Bilibili, TikTok, YouTube or other creator videos without a license or written permission from the rights holder.

The Pixabay Content License does not automatically clear every person's likeness, private property, logo, trademark, artwork or other third-party rights shown in a clip. The manifest therefore records source metadata and keeps content-specific rights review as a separate gate. Never infer that an API result alone guarantees unrestricted commercial use.

## Natural Vietnamese narration

The existing Piper voice is retained as an offline fallback. The next production iteration should use a licensed neural Vietnamese voice provider and preserve a fallback path. Voice selection must not imitate a real person without consent. A neural-sounding voice alone does not guarantee that the voice model or provider terms permit commercial publication.

## Publishing gate

A footage manifest marked `manual_content_rights_review_required` is not publishable. The render pipeline must not silently treat downloaded clips as cleared assets. Only assets with a documented applicable license and all necessary additional releases may pass the final rights audit.

## Per-clip rights review (mandatory)

A provider license label or an owner-level environment flag is not sufficient by itself.
Before an asset can pass release audit, each item in `visuals-manifest.json` must contain
a `rights_review` record with all of the following:

- `decision: approved`
- `reviewed_by`: the actual reviewer
- `reviewed_at`: an ISO-8601 timestamp
- `rights_basis`: the specific license/permission checked
- `likeness_release`, `property_release`, `trademark_review`: each set to
  `cleared` or `not_applicable`, based on actual inspection

Do not mark a field cleared without evidence. If a clip contains identifiable people,
private property, artwork, or trademarks and the required permission is unclear, reject
that clip and replace it with another asset. This review record is an audit trail, not a
legal guarantee. The owner must also set `BQI_STOCK_RIGHTS_CONFIRMED=YES` only after
personally reviewing all selected assets. The uploader independently checks every asset
record; missing review data blocks publication.
