# BQI YouTube Autonomous Agent

Tự động nghiên cứu và chuẩn bị nội dung cho kênh **BQI.P11** (@BQI.P11), mục tiêu 1 video dài + 1 Short mỗi ngày.

## Production workflow
Workflow `.github/workflows/daily.yml` nối research → xác minh nội dung nguồn → tải video từ Douyin được phép sử dụng hoặc nguồn dự phòng có giấy phép mở đã được kiểm tra → tạo lời thuyết minh → lồng tiếng Việt → dựng trực tiếp trên footage nguồn → phụ đề → technical QC → release audit → YouTube upload.

- Nguồn footage ưu tiên: **Douyin** (douyin.com, www.douyin.com, v.douyin.com). Nguồn dự phòng: **Wikimedia Commons** hoặc creator-published media có giấy phép mở được hỗ trợ; phải ghi trang File, URL tệp gốc, giấy phép, tác giả, attribution và human rights review. Downloader Commons chỉ tải trực tiếp từ upload.wikimedia.org; không chấp nhận URL máy chủ ngoài danh sách cho phép.
- Video dài: 16:9, H.264, AAC, phụ đề nhúng; chỉ dùng `long_video_source`.
- Short: 9:16, H.264, AAC, phụ đề nhúng; chỉ dùng `short_video_source`. Pipeline từ chối hai URL trùng nhau và không chia/crop lại cùng một clip.
- Chấp nhận phim người đóng (`live_action`), hoạt hình (`animation`), video AI tạo sinh (`ai_generated`) và footage/nhãn nguồn chưa xác định (`unknown`). Ghi đúng nhãn đã biết; không tự suy đoán hoặc biến `unknown` thành đã xác minh. Yêu cầu người vận hành xem trực tiếp footage (`human_visual_reviewed: true`).
- Cho phép tiếp nhận footage AI tạo sinh và footage có nhãn loại/nguồn gốc `unknown`; không tự tạo cảnh AI mới trong bước dựng. Không thay footage nguồn bằng stock, slideshow hoặc thẻ minh họa.
- Nhân vật phải có preset voice riêng; còn speaker chưa map sẽ chặn upload.
- Bản dịch máy chưa được người kiểm tra sẽ không qua automated quality gate.
- RSS chỉ dùng làm tín hiệu tìm kiếm. URL nguồn để tải và dựng phải là link Douyin hoặc nguồn dự phòng Commons đã qua kiểm tra giấy phép; không lấy URL từ bài báo hoặc nền tảng không được hỗ trợ.
- Nguồn phải có căn cứ quyền tải, biên tập và tái sử dụng trước khi đăng. Nhãn AI hoặc nguồn gốc không rõ không tự động loại video khỏi khâu tiếp nhận/biên tập, nhưng cũng không chứng minh quyền tái sử dụng; hệ thống không được tự đánh dấu `download_authorized: true` khi chưa có căn cứ.
- SaveTik là công cụ web yêu cầu dán link và bấm tải. Trang công khai không cung cấp API tự động được tài liệu hóa; hệ thống không được gọi endpoint riêng tư, giả lập vượt kiểm soát, hoặc tuyên bố đã tải qua SaveTik khi chưa thực hiện. Tham chiếu: https://savetik.io/vi/douyin-video-downloader
- Thứ tự lấy media: tệp video do chủ sở hữu cung cấp (`provided_media_path`) → GitHub Release asset công khai được ghim bằng tag/tên tệp/SHA-256 → yt-dlp với extractor Douyin công khai. Release asset được tải theo đúng repository/tag/tên asset, stream có giới hạn dung lượng và kiểm tra SHA-256 trước khi dùng. Không commit MP4 vào Git; không gọi website downloader tự động hoặc API riêng tư. Nếu asset thiếu, sai checksum hoặc các phương thức khác không có media hợp lệ, job BLOCK.
- Lịch tự động không đăng công khai. Public upload chỉ khi chủ kênh chủ động chạy workflow thủ công và bật publish sau khi kiểm tra.

## Required GitHub Actions secrets
See [docs/SETUP_CHECKLIST.md](docs/SETUP_CHECKLIST.md) for setup:
- `BQI_SOURCE_EVIDENCE_FEED_URL` (nếu dùng): feed chỉ được chứa các gói nguồn Douyin hoặc Commons đã qua kiểm tra giấy phép và rights review.
- `BQI_SOURCE_EVIDENCE_JSON`: một JSON object schema v2 hoặc array các object độc lập; mỗi object có hai object `long_video_source`, `short_video_source`. `matched_trend_title`/`matched_trend_url` là tùy chọn với cặp nguồn do chủ kênh cung cấp; pipeline gắn nhãn `owner_supplied_source`, không coi đó là trend đã khám phá. Mỗi object nguồn phải có link Douyin hoặc trang File Commons khác nhau, phân loại footage/nhãn AI và nguồn gốc tác giả có thể là `unknown` (Douyin URL vẫn là địa chỉ truy xuất), tối thiểu 6 phân đoạn, bản dịch do người cung cấp/kiểm tra và căn cứ quyền tải-biên tập-tái sử dụng.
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

## Cloud media intake bằng GitHub Releases
Repository hiện công khai. Upload hai video được phép sử dụng thành hai assets khác nhau của một GitHub Release, rồi khai báo `github_release_asset` trong từng object nguồn với `tag_name`, `asset_name` và SHA-256 chính xác. Runner tải trực tiếp asset từ đúng Release và kiểm tra checksum; không cần token hoặc secret mới. Xem [docs/SETUP_CHECKLIST.md](docs/SETUP_CHECKLIST.md).

## Media fallback
Nếu đã tải video bằng chức năng chính thức của Douyin hoặc nhận tệp trực tiếp từ chủ sở hữu, có thể đặt tệp trong workspace (ví dụ `input/source_media/123456789.mp4`) và thêm `provided_media_path` với đường dẫn tương đối đó vào object nguồn tương ứng. Adapter sẽ dùng tệp này trước yt-dlp, sao chép vào thư mục sản xuất, ghi SHA-256 và metadata. Đường dẫn tuyệt đối hoặc đường dẫn thoát khỏi workspace bị từ chối. Không đưa video lớn/có bản quyền vào Git nếu không cần thiết; GitHub Actions runner chỉ thấy tệp nếu tệp được cung cấp trong workspace của lần chạy đó. Đây là fallback nhận tệp, không phải downloader web tự động.

## Source and rights constraints
Public Douyin share URLs are the primary production source. A restricted Wikimedia Commons fallback is supported only for exact CC BY / CC BY-SA 3.0 or 4.0 licenses with the canonical license URL, creator, attribution, direct upload.wikimedia.org media URL, and a completed human rights review. The source package must document permission to download, edit, and reuse for the intended YouTube use. Do not bypass DRM, login, anti-bot, region, or other access restrictions. A downloader's ability to return an MP4 is not a reuse license.

## Douyin-first source discovery

The daily research configuration now searches public Douyin web results using the configured Chinese topic queries. Search results are discovery leads only: the agent records a Douyin URL and video ID but does not claim that the video content, creator identity, AI label, or reuse rights have been verified. The public web search adapter uses no login cookies, private APIs, proxies, forged signatures, or access-control bypasses. If Douyin returns a login wall, rate limit, or an unrecognized page, the provider reports the failure and does not fabricate results.

A discovered Douyin link is not automatically a production-ready source. Before download/editing, the source package still needs content review, accurate transcript/translation metadata, a human-reviewed speaker map, and a truthful basis for download and reuse authorization. Public visibility alone is not permission to republish. AI-generated and unknown-origin footage may be accepted as content types when accurately labelled; unknown origin does not imply reuse rights.

## Wikimedia Commons fallback intake

The current fallback candidate catalog is [research/open_licensed_chinese_media_2026-12-14.json](research/open_licensed_chinese_media_2026-12-14.json). It includes *Hutong Meow* (2014), CC BY 3.0, by Kaide Wang. The catalog entry is a lead, not a production-ready asset: ingest the original media, inspect the complete video and embedded third-party elements, complete territory/platform review, and add a human rights review before the release gate can pass.

For a Commons source package, set `platform: "Wikimedia Commons"`, `source_url` to the canonical Commons `/wiki/File:...` page, `media_download_url` to the direct `upload.wikimedia.org` original, and include `license`, canonical `license_url`, `creator`, `attribution`, `download_authorized: true`, and `download_authorization_basis`. The `rights_review` object must contain an approved decision, reviewer, timezone-aware timestamp, rights basis, and clearance/not-applicable decisions for likeness, property, and trademark checks. The automated gate also requires content verification, at least six bilingual segments, and distinct long/short source URLs. It does not infer permission from a file being downloadable.

## Dựng footage theo edit plan

Công cụ dựng nhiều đoạn footage thật từ các mốc cắt do người biên tập chọn và kiểm tra SHA-256 từng nguồn: [docs/FOOTAGE_ASSEMBLY.md](docs/FOOTAGE_ASSEMBLY.md). Có lệnh kiểm tra video dài và Shorts không dùng trùng tệp nguồn. Đây là preview nội bộ; không tự chọn cảnh, không tạo cảnh AI và không tự đăng công khai.
