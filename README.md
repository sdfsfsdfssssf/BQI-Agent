# BQI YouTube Autonomous Agent

Tự động nghiên cứu và chuẩn bị nội dung cho kênh **CHUYỆN SAU 0 GIỜ** (@chuyensau0gio-i5d), mục tiêu 1 video dài + 1 Short mỗi ngày.

## Production workflow
Workflow `.github/workflows/daily.yml` nối research → source verification → script/translation → VieNeu speaker-aware dubbing → Pixabay footage per scene → FFmpeg MP4 rendering → embedded subtitles → technical QC → release audit → YouTube upload.

- Video dài: 16:9, H.264, AAC, phụ đề nhúng.
- Short: 9:16, H.264, AAC, phụ đề nhúng.
- Nhân vật phải có preset voice riêng; còn speaker chưa map sẽ chặn upload.
- Footage không khớp cảnh hoặc thiếu cảnh sẽ chặn phát hành; không lấp bằng ảnh chung.
- Machine translation chưa được người kiểm tra sẽ không qua automated quality gate.
- Source RSS/Bilibili metadata chỉ để phát hiện trend; source evidence phải được xác minh riêng.
- Upload có trạng thái idempotency để tránh tự đăng trùng sau lỗi mạng.

## Required GitHub Actions secrets
See [docs/SETUP_CHECKLIST.md](docs/SETUP_CHECKLIST.md) for setup:
- `BQI_SOURCE_EVIDENCE_JSON`
- `PIXABAY_API_KEY`
- `BQI_TTS_SPEAKER_MAP_JSON`
- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN`

Workflow is configured for public upload after all release gates pass, as explicitly requested by the channel owner. Missing secrets or failed gates result in a blocked run, never a fake success.

## Run locally
```bash
python -m pip install -r requirements.txt
python -m pip install -r requirements-translation.txt
python scripts/install_translation_model.py
python -m pip install -r requirements-production.txt
python -m bqi_agent.cli run
python -m unittest discover -s tests -v
```

## Rights and footage note
Pixabay stock footage is not the original viral clip from Chinese social platforms. Provider license metadata is retained. The separate manual copyright-confirmation step is disabled by owner configuration, but the agent does not certify legal ownership, model/property releases, trademarks or permission for every use. Do not download/reuse creator footage without appropriate authorization.


## Automatic provider failover
- Trend discovery falls back from Google News RSS to Bing News RSS and then GDELT DOC API. Bilibili remains an independent, best-effort platform signal.
- Real stock footage search tries Pixabay first and Pexels second. Configure optional `PEXELS_API_KEY` to activate the backup provider.
- Provider failures are recorded in research/footage diagnostics. Unknown scenes remain unmatched; unrelated clips are never inserted.
- Missing or malformed source evidence now triggers an original metadata-only commentary fallback: Vietnamese narration, original illustrated cards, embedded subtitles and MP4 technical QC. It is explicitly labeled as unverified commentary, never as a translation or reconstruction of the Chinese source video, and release audit blocks public upload.
- Push events no longer publish publicly. Daily schedule is the unattended publishing trigger; manual dispatch defaults to no public upload and requires the `publish` input.
