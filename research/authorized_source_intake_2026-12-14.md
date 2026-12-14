# Authorized source intake — 2026-12-14

## Scope and provenance

This report covers only the two source files previously supplied by the channel owner and stored in the published GitHub Release `daily-sources-20261213`. The workflow downloaded the exact Release URLs and verified byte size plus SHA-256. This does not grant reuse rights for any other Douyin post.

| Source ID | File | Duration | Video | Audio | ASR segments |
|---|---|---:|---|---|---:|
| 7703599524312386866 | `SaveTik.io_7703599524312386866.mp4` | 265.518730 s | H.264 1024×576 | AAC | 142 |
| 7704327841667730729 | `SaveTik.io_7704327841667730729.mp4` | 267.050998 s | H.264 1024×576 | AAC | 162 |

Both exact file hashes passed:
- `7703599524312386866`: `1cb6d789e6cec1e3140d2139155c650a21616fb53748f7aa520a33f25473953f`
- `7704327841667730729`: `3b50dfd5f18edede608f5a6b1e45eb65ea9209f549875b07a491dc03adaeadce`

## Inspection observations

- Contact sheets were generated from each original. They show a Chinese supernatural/comedy short-drama sequence with overseas/UK investigation scenes, a suspected attached entity, police involvement, and references in the ASR draft to an 18-year-old named Emily Carter and a Hong Kong feng-shui clue.
- The two Douyin IDs are distinct files but appear to belong to the same story/series. Do not treat them as two unrelated story topics. Long and Short may use different source IDs, but editorial review must avoid repeating the same scene or plot beats.
- The visual inspection was a contact-sheet review only; it is not a frame-by-frame content verification.

## ASR output

- Model: faster-whisper `base`, CPU, language hint `zh`.
- Source 7703599524312386866: 142 segments; 23 contain Latin/English text; 35 are very short (2 characters or fewer).
- Source 7704327841667730729: 162 segments; 42 contain Latin/English text; 22 are very short (2 characters or fewer).
- The ASR text contains obvious recognition errors, code-switching, repeated fragments, and unintelligible passages. Language probability alone is not a transcript-quality guarantee.
- All segments remain `asr_unverified`. No Vietnamese translation, speaker identity, character-to-voice mapping, or final subtitle timing has been approved.

## Production gate

Status: `source_intake_passed_asr_draft_only`.

Allowed next steps: human-check the Chinese dialogue against the original audio/video, draft Vietnamese translation, review visual alignment, write separate scripts for the two source IDs, then test VieNeu narration and render private review drafts.

Blocked: treating ASR as final subtitles, inventing speaker labels, asserting the content is fully verified, or publishing to YouTube. Public publishing remains disabled.
