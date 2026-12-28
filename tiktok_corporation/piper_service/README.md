# BQI.P11 Vietnamese Piper TTS service

A small, isolated CPU-only voice service for the main BQI.P11 app. It uses the five fixed, preset voices in the CakeByVPBank Vietnamese Piper v3 model. It does not clone voices or expose a public synthesis endpoint.

## Runtime

- Python 3.13.3
- Piper TTS 1.9.2 (GPL-3.0-or-later)
- Vietnamese voice model weights (MIT)
- CPU inference, one synthesis at a time
- Free Render web service, Singapore
- Model downloaded during build; no paid API or per-request fee

## Voices

| ID | Voice | Region | Gender |
|---:|---|---|---|
| 0 | Ngọc Lan | North | Female |
| 1 | Minh Anh | North | Female |
| 2 | Quang Huy | North | Male |
| 3 | Thu Hà | North | Female |
| 4 | Yến Nhi | South | Female |

## Endpoints

- GET /health: public, read-only runtime status; never returns secrets.
- POST /synthesize: requires Authorization: Bearer token, JSON body with text and speaker_id, returns WAV bytes.

Text is limited to 4,000 characters, voice IDs are allowlisted, output WAV is validated, and synthesis is serialized to keep memory bounded. The service rejects requests if observed cgroup memory after model load exceeds 480 MiB. Render Free services sleep when idle; the first request may incur a cold start. If this worker runs out of memory, it is isolated from the main BQI.P11 web service.

## Licensing and attribution

- Model weights and preset voice assets: MIT, from CakeByVPBank/piper-pgl-v4-vi_VN-version39_epoch39. Credit Cake by VPBank, Piper TTS by Michael Hansen, rhasspy/piper-voices, and OHF-Voice/piper1-gpl.
- Piper runtime and bundled eSpeak-NG: GPL-3.0-or-later. See LICENSES/GPL-3.0.txt and the corresponding source at https://github.com/OHF-Voice/piper1-gpl. This is a separate network service, not linked into the BQI.P11 application.
- See LICENSES/MODEL-MIT.txt for the model license notice.

Generated audio is synthetic. It must be listened to, fact-checked, and reviewed before publication.
