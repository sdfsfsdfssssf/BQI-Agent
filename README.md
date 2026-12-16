# BQI YouTube Autonomous Agent

Tự động nghiên cứu và chuẩn bị nội dung cho kênh **BQI.P11** (@BQI.P11), mục tiêu 1 video dài + 1 Short mỗi ngày.

## Production workflow
Workflow `.github/workflows/daily.yml` nối research → xác minh nội dung nguồn → tải video từ Douyin → tạo lời thuyết minh → lồng tiếng Việt → dựng trực tiếp trên footage nguồn → phụ đề → technical QC → release audit → YouTube upload.

- Nguồn footage duy nhất: **Douyin** (`douyin.com` và các tên miền con chính thức như `www.douyin.com`, `v.douyin.com`, `m.douyin.com`, `jingxuan.douyin.com`). Bộ lọc chỉ chấp nhận hostname kết thúc đúng bằng `.douyin.com`, không nhận tên miền giả mạo hoặc nền tảng khác.
- Video dài: 16:9, H.264, AAC, phụ đề nhúng; chỉ dùng `long_video_source`.
- Short: 9:16, H.264, AAC, phụ đề nhúng; chỉ dùng `short_video_source`. Pipeline từ chối hai URL trùng nhau và không chia/crop lại cùng một clip.
- Chấp nhận phim người đóng (`live_action`), hoạt hình (`animation`), video AI tạo sinh (`ai_generated`) và footage/nhãn nguồn chưa xác định (`unknown`). Ghi đúng nhãn đã biết; không tự suy đoán hoặc biến `unknown` thành đã xác minh. Yêu cầu người vận hành xem trực tiếp footage (`human_visual_reviewed: true`).
- Cho phép tiếp nhận footage AI tạo sinh và footage có nhãn loại/nguồn gốc `unknown`; không tự tạo cảnh AI mới trong bước dựng. Không thay footage nguồn bằng stock, slideshow hoặc thẻ minh họa.
- Nhân vật phải có preset voice riêng; còn speaker chưa map sẽ chặn upload.
- Bản dịch máy chưa được người kiểm tra sẽ không qua automated quality gate.
- RSS chỉ dùng làm tín hiệu tìm kiếm. URL nguồn để tải và dựng bắt buộc là link Douyin; không lấy URL từ bài báo hoặc nền tảng không được hỗ trợ.
- Nguồn phải có căn cứ quyền tải, biên tập và tái sử dụng trước khi đăng. Nhãn AI hoặc nguồn gốc không rõ không tự động loại video khỏi khâu tiếp nhận/biên tập, nhưng cũng không chứng minh quyền tái sử dụng; hệ thống không được tự đánh dấu `download_authorized: true` khi chưa có căn cứ.
- SaveTik là công cụ web yêu cầu dán link và bấm tải. Trang công khai không cung cấp API tự động được tài liệu hóa; hệ thống không được gọi endpoint riêng tư, giả lập vượt kiểm soát, hoặc tuyên bố đã tải qua SaveTik khi chưa thực hiện. Tham chiếu: https://savetik.io/vi/douyin-video-downloader
- Workflow `.github/workflows/source-intake.yml` nhận hai URL Douyin khác nhau và hai video ID tương ứng; không nhận tệp tải lên, URL nền tảng khác hoặc GitHub Release asset. Người chạy phải xác nhận có quyền tải/biên tập/tái sử dụng và ghi căn cứ riêng cho từng nguồn. Bộ tải thủ công chỉ thử truy cập công khai bằng yt-dlp, không dùng cookie đăng nhập, proxy hoặc API riêng tư. Workflow rà soát ứng viên `.github/workflows/douyin-candidate-review.yml` có thể mở trang Douyin công khai bằng trình duyệt ẩn danh để lấy guest cookie do chính trang cấp, rồi thử lại yt-dlp; không đăng nhập, không dùng profile/cookie tài khoản, không giải CAPTCHA, không vượt login wall, anti-bot, rate limit hoặc kiểm soát truy cập. Nếu Douyin vẫn yêu cầu cookie mới hoặc chặn truy cập, quy trình phải ghi thất bại thay vì tìm cách né hạn chế.
- Workflow source intake tạo manifest SHA-256, metadata, contact sheet và bản ASR tiếng Trung chưa xác minh; đây chưa phải video hoàn chỉnh và không tự xác nhận giấy phép/quyền tái sử dụng.
- Lịch tự động không đăng công khai. Public upload chỉ khi chủ kênh chủ động chạy workflow thủ công và bật publish sau khi kiểm tra.

## Required GitHub Actions secrets
See [docs/SETUP_CHECKLIST.md](docs/SETUP_CHECKLIST.md) for setup:
- `BQI_SOURCE_EVIDENCE_FEED_URL` (nếu dùng): feed chỉ được chứa các gói nguồn Douyin.
- `BQI_SOURCE_EVIDENCE_JSON`: một JSON object schema v2 hoặc array các object độc lập; mỗi object có hai object `long_video_source`, `short_video_source`. `matched_trend_title`/`matched_trend_url` là tùy chọn với cặp nguồn do chủ kênh cung cấp; pipeline gắn nhãn `owner_supplied_source`, không coi đó là trend đã khám phá. Mỗi object nguồn phải có link Douyin khác nhau, phân loại footage/nhãn AI và nguồn gốc tác giả có thể là `unknown`, tối thiểu 6 phân đoạn, bản dịch do người cung cấp/kiểm tra và căn cứ quyền tải-biên tập-tái sử dụng.
- `BQI_TTS_SPEAKER_MAP_JSON`
- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN`

For a one-off manual run, the GitHub Actions workflow also accepts `source_evidence_json` and `tts_speaker_map_json` inputs, which take precedence over the corresponding repository secrets for that run only. Invalid JSON diagnostics report line/column without printing secret contents. These inputs do not replace the persistent feed/secrets used by the daily schedule.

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
Public Douyin share URLs are the only supported production video source. The source package must document a truthful basis to download, edit, and reuse the footage for the intended YouTube use. Do not bypass DRM, login, anti-bot, region, or other access restrictions. A downloader's ability to return an MP4 is not a reuse license.

## Douyin-first source discovery

The daily research configuration now searches public Douyin web results using the configured Chinese topic queries. Search results are discovery leads only: the agent records a Douyin URL and video ID but does not claim that the video content, creator identity, AI label, or reuse rights have been verified. The public web search adapter uses no login cookies, private APIs, proxies, forged signatures, or access-control bypasses. If Douyin returns a login wall, rate limit, or an unrecognized page, the provider reports the failure and does not fabricate results.

A discovered Douyin link is not automatically a production-ready source. Before download/editing, the source package still needs content review, accurate transcript/translation metadata, a human-reviewed speaker map, and a truthful basis for download and reuse authorization. Public visibility alone is not permission to republish. AI-generated and unknown-origin footage may be accepted as content types when accurately labelled; unknown origin does not imply reuse rights.

## Dựng footage theo edit plan

Công cụ dựng nhiều đoạn footage thật từ các mốc cắt do người biên tập chọn và kiểm tra SHA-256 từng nguồn: [docs/FOOTAGE_ASSEMBLY.md](docs/FOOTAGE_ASSEMBLY.md). Có lệnh kiểm tra video dài và Shorts không dùng trùng tệp nguồn. Đây là preview nội bộ; không tự chọn cảnh, không tạo cảnh AI và không tự đăng công khai.


## Tự động rà soát ứng viên Douyin (không đăng)

Workflow `.github/workflows/douyin-candidate-review.yml` chạy hằng ngày lúc 08:30 giờ Việt Nam, khi danh sách seed thay đổi trên `main`, hoặc khi chủ kênh chạy thủ công. Trước mỗi lần tải, script `scripts/refresh_douyin_review_targets.py` tìm ứng viên từ các truy vấn Douyin công khai, chỉ giữ URL HTTPS trên tên miền Douyin chính thức, kiểm tra ID và loại trùng. Nếu không tìm được hai ứng viên mới, dùng hai URL seed đã ghi rõ làm phương án dự phòng và lưu chẩn đoán tìm kiếm. Workflow tải tối đa hai video chỉ cho **rà soát nội bộ** bằng chế độ `--review-only`; quyền tái sử dụng vẫn để `unverified`, `production_use_approved=false`, và không có bước upload YouTube. Nếu Douyin từ chối truy cập công khai (403, login wall, CAPTCHA hoặc rate limit), workflow ghi lỗi và không né hạn chế.

Danh sách seed là các kết quả tìm kiếm công khai ngày 2026-12-16, không phải xác minh nội dung hoặc quyền sử dụng. Thời lượng và loại footage chỉ được kết luận sau khi tải được và kiểm tra trực tiếp. Chỉ khi tải được đủ hai video khác nhau, workflow mới ghi hai ID vào seed để tránh rà soát lặp lại ngày hôm sau; nếu tải thiếu/hỏng thì giữ seed cũ để thử lại. Artifact có tên `bqi-douyin-internal-review-<run_id>`, retention 14 ngày.
