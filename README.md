# BQI YouTube Autonomous Agent

Tự động nghiên cứu và chuẩn bị nội dung cho kênh **BQI.P11** (@BQI.P11), mục tiêu 1 video dài + 1 Short mỗi ngày.

## Production workflow
Workflow `.github/workflows/daily.yml` nối research → xác minh nội dung nguồn → tải video Douyin được phép sử dụng → tạo lời thuyết minh → lồng tiếng Việt → dựng trực tiếp trên footage nguồn → phụ đề → technical QC → release audit → YouTube upload.

- Nguồn footage sản xuất: **chỉ Douyin** (douyin.com, www.douyin.com, v.douyin.com). Các nền tảng khác bị từ chối ở cả bước kiểm tra evidence và downloader.
- Video dài: 16:9, H.264, AAC, phụ đề nhúng; chỉ dùng `long_video_source`.
- Short: 9:16, H.264, AAC, phụ đề nhúng; chỉ dùng `short_video_source`. Pipeline từ chối hai URL trùng nhau và không chia/crop lại cùng một clip.
- Không tạo cảnh video bằng AI, không thay footage bằng stock, slideshow hoặc thẻ minh họa.
- Nhân vật phải có preset voice riêng; còn speaker chưa map sẽ chặn upload.
- Bản dịch máy chưa được người kiểm tra sẽ không qua automated quality gate.
- RSS chỉ dùng làm tín hiệu tìm kiếm. URL nguồn để tải và dựng bắt buộc phải là link Douyin, không được lấy URL từ bài báo hoặc nền tảng khác.
- Nguồn phải có căn cứ quyền tải, biên tập và tái sử dụng. Link công khai hoặc tải được không tự chứng minh có quyền.
- SaveTik là công cụ web yêu cầu dán link và bấm tải. Trang công khai không cung cấp API tự động được tài liệu hóa; hệ thống không được gọi endpoint riêng tư, giả lập vượt kiểm soát, hoặc tuyên bố đã tải qua SaveTik khi chưa thực hiện. Tham chiếu: https://savetik.io/vi/douyin-video-downloader
- Nếu downloader công khai không hoạt động hoặc nguồn bị giới hạn, job phải BLOCK; không chuyển sang nền tảng khác.
- Lịch tự động không đăng công khai. Public upload chỉ khi chủ kênh chủ động chạy workflow thủ công và bật publish sau khi kiểm tra.

## Required GitHub Actions secrets
See [docs/SETUP_CHECKLIST.md](docs/SETUP_CHECKLIST.md) for setup:
- `BQI_SOURCE_EVIDENCE_FEED_URL` (nếu dùng): feed chỉ được chứa các gói nguồn Douyin hợp lệ.
- `BQI_SOURCE_EVIDENCE_JSON`: một JSON object schema v2, có `matched_trend_title`/`matched_trend_url` ở cấp ngoài và hai object `long_video_source`, `short_video_source`. Mỗi object phải có link Douyin khác nhau, tối thiểu 6 phân đoạn, bản dịch do người cung cấp/kiểm tra và căn cứ quyền tải-biên tập-tái sử dụng.
- `BQI_TTS_SPEAKER_MAP_JSON`
- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN`

## Run locally
```bash
python -m pip install -r requirements.txt
python -m pip install -r requirements-translation.txt
python scripts/install_translation_model.py
python -m pip install -r requirements-production.txt
python -m bqi_agent.cli run
python -m unittest discover -s tests -v
```

## Source and rights constraints
Only public Douyin share URLs are accepted for production. The source owner must have authorized downloading, editing, and reuse for the intended YouTube use. Do not bypass DRM, login, anti-bot, region, or other access restrictions. A downloader's ability to return an MP4 is not a reuse license.
