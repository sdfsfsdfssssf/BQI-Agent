# BQI YouTube Autonomous Agent

Tự động nghiên cứu và chuẩn bị nội dung cho kênh **BQI.P11** (@BQI.P11), mục tiêu 1 video dài + 1 Short mỗi ngày.

## Production workflow
Workflow `.github/workflows/daily.yml` nối research → xác minh nguồn → tải video nguồn được phép → tạo lời thuyết minh → VieNeu speaker-aware dubbing → dựng trực tiếp từ footage nguồn → phụ đề → technical QC → release audit → YouTube upload. Metadata RSS chỉ giúp tìm chủ đề, không phải video nguồn.

- Video dài: 16:9, H.264, AAC, phụ đề nhúng.
- Short: 9:16, H.264, AAC, phụ đề nhúng.
- Nhân vật phải có preset voice riêng; còn speaker chưa map sẽ chặn upload.
- Thiếu video nguồn thực tế, không tải được, hoặc footage không khớp cảnh sẽ BLOCK; không tạo thẻ minh họa, stock thay thế, slideshow hay video tự dựng.
- Bản dịch máy chưa được người kiểm tra sẽ không qua automated quality gate. Kịch bản dùng bản dịch do người cung cấp/đã rà soát có thể qua cổng tự động theo tiêu chí cấu trúc và đối chiếu nguồn; không được ghi nhận là người duyệt thủ công.
- Source RSS/Bilibili metadata chỉ để phát hiện trend; source evidence phải được xác minh riêng.
- Feed nguồn được làm mới trước mỗi lượt chạy; nếu feed không khả dụng, workflow mới dùng source evidence secret dự phòng. Feed không tự cấp quyền hoặc tự xác minh nội dung.
- Production đọc upload ledger đã khôi phục trước khi chọn nguồn; nguồn đã đăng đủ long + short sẽ bị loại khỏi lượt sản xuất tiếp theo, nguồn có trạng thái upload chưa rõ sẽ bị chặn cho đến khi đối chiếu.
- Upload dùng sổ `bqi-upload-ledger` được khôi phục từ workflow run trước và lưu lại thành artifact 90 ngày; khóa theo nguồn + định dạng (long/short), ghi intent trước khi gọi YouTube API và chặn retry nếu trạng thái không rõ. Đây là chống đăng trùng xuyên các lần chạy, không chỉ trong một runner.

## Required GitHub Actions secrets
See [docs/SETUP_CHECKLIST.md](docs/SETUP_CHECKLIST.md) for setup:
- `BQI_SOURCE_EVIDENCE_FEED_URL` (khuyến nghị): URL raw JSON feed được cập nhật hằng ngày trên raw.githubusercontent.com, gist.githubusercontent.com hoặc gitlab.com; workflow tải mới mỗi lần chạy và kiểm tra schema trước khi dùng.
- `BQI_SOURCE_EVIDENCE_JSON` (fallback): một JSON object hoặc mảng JSON gồm nhiều gói nguồn độc lập; mỗi gói phải khớp trend bằng `matched_trend_title` hoặc `matched_trend_url`.
- `BQI_TTS_SPEAKER_MAP_JSON`
- `editorial_approval_json` là tùy chọn cho lần chạy thủ công; nếu bỏ trống, pipeline dùng `automated_quality_gate` sau khi xác minh đủ nguồn, bản dịch do người cung cấp/đã rà soát và kịch bản long + short. Đây không phải xác nhận của con người.
- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN`

Daily scheduled runs may research and prepare drafts, but they never publish publicly. Public upload is available only from a manual workflow dispatch when the channel owner explicitly enables `publish`, the persistent upload ledger has been restored, and every source, voice, media, and release gate passes. Missing secrets or failed gates result in a blocked run, never a fake success.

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
Stock footage chung từ Pixabay/Pexels không được coi là video viral gốc. Chỉ tải video nguồn từ URL HTTPS công khai được hỗ trợ (Bilibili, YouTube, Douyin, Kuaishou, Vimeo, Dailymotion, Archive.org, Wikimedia Commons) và khi có căn cứ quyền tải/sử dụng phù hợp; lưu metadata nguồn. Không vượt DRM, anti-bot hoặc hạn chế nền tảng. Nếu không có đường tải hợp lệ, báo BLOCK.


## Automatic provider failover
- Trend discovery falls back from Google News RSS to Bing News RSS and then GDELT DOC API. Bilibili remains an independent, best-effort platform signal. Public captions are fetched through the Bilibili API first, then one yt-dlp public-subtitle fallback for supported Bilibili/YouTube/Douyin/Kuaishou/Vimeo/Dailymotion/Archive.org/Wikimedia Commons/Kuaishou/Vimeo/Dailymotion/Archive.org/Wikimedia Commons URLs; subtitle retrieval never downloads the video or bypasses access controls.
- Module `bqi_agent/source_downloader.py` dùng yt-dlp để tải URL video công khai từ Bilibili/YouTube/Douyin, chỉ khi gói evidence khai báo `download_authorized=true` và `download_authorization_basis`. Không dùng cookie, proxy hoặc bypass. Sau đó pipeline lồng tiếng VieNeu, ghép phụ đề và dựng trực tiếp trên video nguồn bằng FFmpeg. Nếu extractor bị chặn hoặc không đủ căn cứ tải/sử dụng, job ghi BLOCKED; không thay bằng stock, slideshow hoặc đồ họa.
- Provider failures are recorded in research/footage diagnostics. Unknown scenes remain unmatched; unrelated clips are never inserted.
- Missing/malformed source evidence hoặc thiếu footage thật: dừng sản xuất, chỉ lưu research diagnostics/source review; không sinh kịch bản giả, không tạo MP4 thay thế.
- Push events and daily schedules never publish publicly. Daily schedule is for research/preparation; public upload requires a manual dispatch with `publish=true` and a restored upload ledger.
