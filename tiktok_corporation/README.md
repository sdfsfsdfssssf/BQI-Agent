# BQI.P11 Autonomous Media Corporation

A separate TikTok-focused corporate control tower, isolated from the legacy YouTube service.

## Current implementation
- Executive board and department charter in `company.json`.
- Cyberpunk dashboard served by Python standard library.
- PostgreSQL task queue and background worker with retry policy when `DATABASE_URL` is configured; SQLite remains available for local development only.
- Startup recovery requeues interrupted running jobs when retry attempts remain, and marks exhausted jobs failed.
- Daily Vietnam-time scheduler (default after 09:00) queues a system audit, department report and CRO trend research once per calendar day; duplicate enqueue is prevented within the active database.
- `GET /api/scheduler-status` reports scheduler configuration; scheduled governance tasks do not call the AI provider.
- Deterministic task handlers: `system_audit`, `department_report`.\n- Authenticated media upload: `POST /api/assets/video` (MP4, max 50 MB) and `POST /api/assets/audio` (WAV, max 15 MB), protected by the admin token.
- FFmpeg render task: `video_render` validates source streams, combines uploaded video and narration into a clean 1080×1920 H.264/AAC MP4 without subtitle streams, then re-probes the rendered file with FFprobe. A failed technical check deletes the invalid output. Download via `GET /api/jobs/{id}/video`.
- Quality gate `quality_review` requires a real render job ID; it independently re-probes the corresponding MP4 and blocks unless 1080×1920 H.264/AAC, audio stream, duration and zero subtitle streams pass, in addition to human script/audio/rights/export checks.
- Rendering requires rights owner, commercial-use and derivative-use declarations, proof reference, reviewer, and explicit manual approval. The service records the declaration; it does not independently authenticate the license.
- Uploads and rendered files use ephemeral Render Free storage under `/tmp/bqi_media`; they may disappear after restart/redeploy. Download outputs promptly.
- Optional local `tts_render` task adapter is implemented for ViPocket-TTS: it invokes the Rust phonemizer and ONNX Runtime only when the CLI, dictionary, model, NumPy, ONNX Runtime and SoundFile already exist. It does not download assets, call a cloud API, or publish. WAV output is written under `/tmp/bqi_media/tts`; the service currently does not have these assets/dependencies, so synthesis remains unavailable until provisioned and smoke-tested.
- Optional `tts_render_donglao` task adapter uses the upstream documented C++ GGUF API (`CppTTS` from `dtts_py`) with a built-in Vietnamese voice. The Q8_0 model is about 60 MiB and the upstream benchmark reports about 87 MiB RAM on a Threadripper reference CPU; this is not a Render benchmark. The adapter is disabled by default (`BQI_DONGLAO_ENABLED=1` required), downloads only the Q8_0 model on first enabled use, caches it under `/tmp/bqi_tts/hf`, and fails closed unless the C++ tools, native shared library, Python text frontend and SoundFile are installed. Render build configuration has not yet been changed, and the adapter has not been smoke-tested on Render. The upstream code and weights are MIT-licensed; only use synthetic voices or voice recordings with permission.
- TikTok publishing/scheduling remains disconnected.
- ViPocket-TTS v1 has been evaluated as a small Apache-2.0 Vietnamese/English ONNX candidate (20.22 MB FP16 model plus a separate ~62.8 MB G2P dictionary). The phonemizer is a pure Rust CLI (no Node runtime required); the service reports whether its binary, Rust toolchain, ONNX Runtime, NumPy, and SoundFile are present. The local TTS adapter and protected task type are implemented, but the service does not currently have these assets/dependencies. It does not download or install them automatically. TTS is not considered operational until all prerequisites and a real audio smoke test pass.
- CRO trend research task: `trend_research`, using the public Google Trends Vietnam RSS feed with Chinese-entertainment keyword filtering and source links; research only, no media download or republication.\n- Daily scheduler queues one CRO → CCO editorial draft task per Vietnam calendar day; drafts retain source provenance and remain unverified/unpublished.
- Provider adapter for OpenAI-compatible chat-completions APIs, defaulting to the Google Gemini API endpoint.
- AI task type: `ai_task`, requiring a configured provider and protected task creation.
- Read-only APIs: `GET /api/company`, `GET /api/agents`, `GET /api/jobs`, `GET /api/ai-status`, `GET /health`.
- Protected task creation: `POST /api/jobs` requires `Authorization: Bearer <BQI_ADMIN_TOKEN>`.

## AI provider configuration
Set these Render environment variables (never commit secrets):
- `AI_API_KEY`: provider API key.
- `AI_MODEL`: exact model identifier supported by the selected provider.
- `AI_BASE_URL`: optional OpenAI-compatible API base URL. Defaults to `https://generativelanguage.googleapis.com/v1beta/openai`.
- `AI_PROVIDER`: optional provider label.

The adapter sends requests to `<AI_BASE_URL>/chat/completions`. Provider usage may incur charges; verify current free quota and billing terms before enabling it. The application does not assume an API key is free.

AI task payload example:
```json
{"kind":"ai_task","payload":{"agent_id":"ceo","prompt":"Prepare a factual weekly operations checklist."}}
```

## Run locally
```bash
python -m unittest discover -s tests -v
python server.py
```

## Render deployment
- Root directory: `tiktok_corporation`
- Runtime: Python
- Build command: `python -m compileall .`
- Start command: `python server.py`
- Health check: `/health`
- Branch: `feature/bqi-tiktok-autonomous-corporation`
- Configure a strong `BQI_ADMIN_TOKEN` before enabling task creation.

## Important limitations
The provider adapter is implemented. Render currently reports a configured Google AI Studio provider; actual content-generation tasks are not scheduled automatically because provider quota and billing are not verified. This does not yet create independent autonomous employees. CRO trend research is running as a rule-based discovery task. Rights verification, video editing, voice generation, TikTok publishing and monetization integrations remain disconnected. The daily scheduler runs deterministic governance tasks and a public trend-discovery query; it does not generate or publish content. Trend research is a discovery signal only and does not grant media rights.

When `DATABASE_URL` is present, the service connects to PostgreSQL at startup and stores jobs and schedule deduplication records there. Without it, local development falls back to SQLite at `/tmp/bqi_tiktok_jobs.sqlite3`. Install `requirements.txt` during the Render build (`pip install -r requirements.txt && python -m compileall .`) so the psycopg driver is available. Render Free may still sleep, so the in-process scheduler pauses while the web service sleeps; durable storage does not make the scheduler 24/7. This remains a best-effort daily scheduler, not a guaranteed always-on scheduler.

No unlicensed republication, unapproved spend, fabricated metrics or unauthorized public publishing.


## Optional Vietnamese TTS — VieNeu-TTS v3 Turbo
- The optional adapter uses the official `vieneu` Python SDK pinned at 3.7.1 and its CPU/ONNX path; it uses only bundled preset voices (no voice cloning).
- The model card states that the model, ONNX exports and preset voice assets are Apache-2.0, and explicitly permits commercial use of generated audio from bundled preset voices. Preserve attribution to `pnnbao97/VieNeu-TTS` and `pnnbao-ump/VieNeu-TTS-v3-Turbo` when redistributing model assets.
- Optional dependencies are isolated in `requirements-tts.txt`; they are deliberately not installed in the default Render Free build. Do not enable on a 512 MB instance. The adapter requires `BQI_VIENEU_ENABLED=1`, the optional SDK, and a container memory limit of at least 2 GiB. The memory guard is conservative and does not guarantee successful inference.
- The first synthesis may download public model assets into the Hugging Face cache; Render Free storage is ephemeral, so the model may need to be downloaded again after restart/redeploy. No paid API or HF token is used.
- Authenticated job kind: `tts_render_vieneu`, payload `{ "text": "...", "voice_id": "Kim Thanh" }`. Download a completed WAV from `GET /api/jobs/{id}/audio`.
- TTS is disabled by default. The dashboard only enables the generate button after local SDK, environment and memory checks pass. A real audio output still requires listening/QC before use.
