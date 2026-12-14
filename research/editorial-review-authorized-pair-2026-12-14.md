# Editorial quality review — authorized source pair (2026-12-14)

## Decision

**HOLD — do not use these two assets for the current BQI.P11 editorial plan.**

This is an editorial-fit hold, not a download or file-integrity failure. Both assets passed byte-size and SHA-256 verification and were decoded by FFprobe. The contact sheets reveal an exorcism / supernatural-investigation storyline with explicit religious iconography and clergy imagery (cross, prayer, church-like ritual setting). The current `config.json` excludes religion / religious themes (`tôn giáo`, `宗教`). The footage therefore conflicts with the channel's current exclusion policy.

The source owner previously authorized these exact files for processing, but that authorization does not override the channel's editorial exclusions. Keep the originals and ASR drafts in the private review artifact; do not build a public-facing episode from them unless the owner explicitly changes the religious-content exclusion.

## Asset-level findings

### 7703599524312386866
- 265.518730 seconds; H.264 1024×576; AAC audio.
- Contact sheet includes an animal close-up, airport/office scenes, characters, a ritual room with candles, a priest holding a cross, and a distressed woman.
- ASR draft has 142 segments. Several early phrases are malformed or nonsensical, and names / specialist terms are unreliable.
- Editorial status: `hold_religious_theme_and_asr_review`.

### 7704327841667730729
- 267.050998 seconds; H.264 1024×576; AAC audio.
- Contact sheet shows the same main characters and a supernatural entity attached to a man, a ritual diagram, and police involvement.
- ASR draft has 162 segments. Several lines are visibly mistranscribed; English dialogue is mixed with Chinese; some short segments are incomplete.
- Editorial status: `hold_religious_theme_and_asr_review`.

## ASR limitations

- Model: faster-whisper `base`, CPU, language hint `zh`.
- Language detection returned Chinese for both files, but this does not certify transcription accuracy.
- The ASR drafts are not human-reviewed. There are no approved Vietnamese translations, speaker identities, character-to-voice mappings, or final subtitle timings.
- Do not pass these drafts directly to TTS or publish them as subtitles. A human must compare each line with the original audio and on-screen context.

## Next production path

1. Keep the current religion exclusion active.
2. Continue Douyin discovery for a separate live-action or animation story that passes the channel's topic filters.
3. Treat new discoveries as candidates only until the content is reviewed and the reuse permission basis is recorded.
4. Once an eligible, authorized source pair is available, repeat the intake, ASR, human translation, speaker review, VieNeu test, rendering, and private QC workflow.
5. Keep public publishing disabled until the owner explicitly approves publication.

## Status fields

```json
{
  "source_intake": "passed",
  "integrity_verification": "passed",
  "media_probe": "passed",
  "contact_sheet_review": "completed",
  "editorial_eligibility": "hold",
  "asr": "draft_unverified",
  "vietnamese_translation": "not_performed",
  "speaker_review": "not_performed",
  "tts": "not_started",
  "render": "blocked",
  "public_publish": false
}
```
