# BQI YouTube Autonomous Agent

Tự động nghiên cứu và chuẩn bị nội dung cho kênh **CHUYỆN SAU 0 GIỜ** (@chuyensau0gio-i5d), mục tiêu 1 video dài + 1 Short mỗi ngày.

## Production workflow
Workflow `.github/workflows/daily.yml` phải nối research → truy xuất và tải video nguồn được phép → xác minh nội dung từng cảnh → viết/dịch lời thuyết minh → VieNeu speaker-aware dubbing → dựng từ footage nguồn đã tải → phụ đề → technical QC → release audit → YouTube upload. Metadata RSS chỉ giúp tìm chủ đề, không phải video nguồn.

- Video dài: 16:9, H.264, AAC, phụ đề nhúng.
- Short: 9:16, H.264, AAC, phụ đề nhúng.
- Nhân vật phải có preset voice riêng; còn speaker chưa map sẽ chặn upload.
- Thiếu video nguồn thực tế, không tải được, hoặc footage không khớp cảnh sẽ BLOCK; không tạo thẻ minh họa, stock thay thế, slideshow hay video tự dựng.
- Machine translation chưa được người kiểm tra sẽ không qua automated quality gate.
- Source RSS/Bilibili metadata chỉ để phát hiện trend; source evidence phải được xác minh riêng.
- Upload có trạng thái idempotency để tránh tự đăng trùng sau lỗi mạng.

## Required GitHub Actions secrets
See [docs/SETUP_CHECKLIST.md](docs/SETUP_CHECKLIST.md) for setup:
- `BQI_SOURCE_EVIDENCE_JSON`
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
Stock footage chung từ Pixabay/Pexels không được coi là video viral gốc. Chỉ tải video nguồn từ URL/API chính thức và khi có quyền truy cập/sử dụng phù hợp; lưu attribution/license metadata. Không vượt DRM, anti-bot hoặc hạn chế nền tảng. Nếu không có đường tải hợp lệ, báo BLOCK.


## Automatic provider failover
- Trend discovery falls back from Google News RSS to Bing News RSS and then GDELT DOC API. Bilibili remains an independent, best-effort platform signal.
- Module `bqi_agent/source_downloader.py` dùng yt-dlp để tải URL video công khai từ Bilibili/YouTube/Douyin, chỉ khi gói evidence khai báo `download_authorized=true` và `download_authorization_basis`. Không dùng cookie, proxy hoặc bypass. Sau đó pipeline lồng tiếng VieNeu, ghép phụ đề và dựng trực tiếp trên video nguồn bằng FFmpeg. Nếu extractor bị chặn hoặc không đủ căn cứ tải/sử dụng, job ghi BLOCKED; không thay bằng stock, slideshow hoặc đồ họa.
- Provider failures are recorded in research/footage diagnostics. Unknown scenes remain unmatched; unrelated clips are never inserted.
- Missing/malformed source evidence hoặc thiếu footage thật: dừng sản xuất, chỉ lưu research diagnostics/source review; không sinh kịch bản giả, không tạo MP4 thay thế.
- Push events no longer publish publicly. Daily schedule is the unattended publishing trigger; manual dispatch defaults to no public upload and requires the `publish` input.
