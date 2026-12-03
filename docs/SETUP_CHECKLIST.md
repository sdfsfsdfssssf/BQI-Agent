# BQI-Agent – cấu hình để tự động tạo video dài, Short và đăng YouTube

Workflow đã được nối thành một luồng có dự phòng nghiên cứu (Google News → Bing News → GDELT) và nguồn video gốc: nghiên cứu → lấy video nguồn bằng phương thức chính thức/được phép → tải video nguồn → xác minh transcript và từng cảnh → viết/dịch lời thuyết minh → lồng tiếng → dựng từ video nguồn → phụ đề → technical QC → release audit → upload YouTube. Module tải nguồn dùng yt-dlp đã được nối vào pipeline. Chỉ tải URL công khai và khi gói evidence có `download_authorized: true` cùng `download_authorization_basis`; không dùng cookie/proxy hoặc vượt chặn nền tảng. Sau khi tải, pipeline tạo lời đọc, phụ đề và dựng từ video nguồn.

Các thông tin xác thực thuộc chủ tài khoản không thể tự sinh hoặc tự cấp quyền thay chủ sở hữu. Không gửi khóa trong ChatGPT, issue, commit hoặc log.

## 1. GitHub Actions Secrets bắt buộc

Mở repository `BQI-Agent` → Settings → Secrets and variables → Actions → New repository secret. Gói duyệt biên tập không còn là secret cố định.

| Secret | Dùng để |
|---|---|
| `BQI_SOURCE_EVIDENCE_JSON` | Một JSON object hoặc mảng JSON gồm nhiều gói nguồn độc lập; mỗi gói có transcript, bản dịch tiếng Việt do người cung cấp, mô tả cảnh, URL và phương pháp xác minh |
| `BQI_TTS_SPEAKER_MAP_JSON` | Ánh xạ mỗi nhãn nhân vật sang preset VieNeu riêng |
| `YOUTUBE_CLIENT_ID` | OAuth YouTube |
| `YOUTUBE_CLIENT_SECRET` | OAuth YouTube |
| `YOUTUBE_REFRESH_TOKEN` | OAuth YouTube |

**Phê duyệt theo từng lần chạy:** không tạo hoặc lưu secret `BQI_EDITORIAL_APPROVAL_JSON`. Lần chạy theo lịch hằng ngày chỉ nghiên cứu và tạo artifact rà soát. Sau khi kiểm tra kịch bản và lấy đúng SHA-256 trong artifact, người duyệt tạo JSON gồm `decision`, `reviewer`, `script_sha256`, `matched_trend_title`, `approved_formats: ["long","short"]` và `approved_at` có múi giờ. Chạy workflow thủ công (Actions → BQI Daily Video Production and YouTube Publishing → Run workflow), dán JSON vào input `editorial_approval_json`; chỉ bật `publish` khi thực sự muốn cho phép đăng công khai. Pipeline kiểm tra lại hash và trend, nên nếu kịch bản thay đổi thì lần chạy bị từ chối an toàn. Không dùng lại hash hoặc danh tính người duyệt cũ. Bản dịch máy chưa được người rà soát vẫn bị chặn.

## 2. Source evidence

Sao chép `input/source_evidence.example.json` thành `input/source_evidence.json` và điền gói nội dung cho trend tương ứng. Nếu có nhiều nguồn, tạo một JSON array gồm các object theo cùng schema; mỗi object là một nguồn độc lập. Chạy validator trên cả file array để kiểm tra từng gói. Trước khi lưu vào GitHub Secrets, chạy `python scripts/validate_source_evidence.py input/source_evidence.json`; chỉ đưa lên khi hiện `VALID SOURCE EVIDENCE`. Khi tạo secret, dán nguyên JSON: một gói là object `{...}`; nhiều gói là array `[{...}, {...}]`. Mỗi gói phải có `matched_trend_title` hoặc `matched_trend_url` trùng với một trend được khám phá. Không thêm dấu nháy bao ngoài, không dán dấu ``` và không dán đường dẫn file. Pipeline chỉ gắn gói khớp tiêu đề/URL; không trộn các phân đoạn của các nguồn khác nhau. Bắt buộc:
- `matched_trend_title` hoặc `matched_trend_url` khớp chính xác mục trend được thu thập.
- `source_url` HTTPS, `platform`, `working_title_vi`.
- `content_verified: true` chỉ sau khi đã đối chiếu video gốc và transcript; ghi `verification_method`.
- `download_authorized: true` và `download_authorization_basis` ghi căn cứ sử dụng: ví dụ video của BQI, giấy phép cho phép chỉnh sửa/tái sử dụng, hoặc chấp thuận của chủ sở hữu.
- Ít nhất 6 phân đoạn, mỗi đoạn có `source_text`, `vietnamese_translation` do người cung cấp, `visual_description` đúng cảnh và `speaker`.
- Bản dịch máy được đánh dấu `machine_translated_pending_human_review` và chặn tự đăng cho đến khi được người kiểm tra.
- Nếu Bilibili cung cấp phụ đề công khai đủ dữ liệu, workflow xuất `output/source-review-draft-YYYY-MM-DD-rank-XX.json` trong artifact. Đây chỉ là phiếu rà soát: các trường bản dịch, mô tả cảnh, người nói và xác minh vẫn để trống; không thể dùng trực tiếp làm source evidence cho sản xuất.

Không dùng RSS headline làm transcript. Không tự lấy hoặc tái sử dụng clip từ Douyin/Bilibili nếu không có quyền truy cập và sử dụng phù hợp.

## 3. Giọng đọc nhiều nhân vật

Thêm secret `BQI_TTS_SPEAKER_MAP_JSON`, ví dụ:
```json
{"Nhân vật A":"Mai Anh","Nhân vật B":"Hải Đăng","Người dẫn":"Thái Sơn"}
```
Tên voice phải trùng preset ID thực tế của VieNeu. Release gate chặn nếu còn nhân vật dùng giọng mặc định hoặc mapping rỗng.

## 4. OAuth YouTube

1. Tạo/chọn Google Cloud project do chủ kênh quản lý.
2. Enable YouTube Data API v3.
3. Tạo OAuth Client ID loại Desktop app, tải JSON.
4. Chạy local: `python -m scripts.generate_youtube_oauth --client-secrets client_secret.json`.
5. Thêm ba secrets `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN` như trên.

Workflow đã được cấu hình đăng public sau khi release audit đạt và ba OAuth secrets hợp lệ, theo yêu cầu tự động đăng của chủ kênh. YouTube vẫn có thể từ chối upload do quota, quyền OAuth, giới hạn API hoặc chính sách kênh.

## 5. Video nguồn gốc

Mục tiêu của BQI là tải video nguồn thực tế từ nền tảng/nhà cung cấp có phương thức truy cập hợp lệ, sau đó cắt dựng chính video đó và lồng tiếng Việt. RSS headline, metadata, Pixabay/Pexels stock clip và thẻ minh họa không được coi là video nguồn. Không vượt DRM, anti-bot, paywall hoặc hạn chế nền tảng. Pipeline dùng yt-dlp để tải URL công khai được hỗ trợ, không dùng cookie/proxy hoặc né cơ chế chặn. Nếu tải không được hoặc thiếu căn cứ quyền sử dụng, pipeline BLOCKED; không thay bằng stock hay hình minh họa.

## 6. Lịch và kiểm tra

- Workflow chạy hằng ngày lúc 01:00 UTC (08:00 Việt Nam, 10:00 Nhật Bản) và có thể chạy thủ công trong Actions.
- Mục tiêu: 1 video dài ngang + 1 Short dọc mỗi ngày.
- Nếu thiếu video nguồn đã tải hợp lệ, source evidence khớp video, bản dịch được rà soát, footage, speaker map, MP4/QC hoặc OAuth, hệ thống sẽ báo BLOCKED và không đăng.
- Xem MP4 và báo cáo tại Actions → run mới nhất → Artifacts.
- Upload có lưu trạng thái trước khi gọi API; nếu kết quả không rõ, hệ thống yêu cầu đối chiếu YouTube Studio thay vì tự upload lại và gây trùng.

Không có cách hợp lệ để tự tạo thay chủ sở hữu OAuth token, API key hoặc bằng chứng nội dung nguồn.


## Chế độ chạy an toàn
- Nếu thiếu source evidence hợp lệ hoặc speaker map đủ cho từng nhân vật, workflow vẫn chạy nghiên cứu trend hằng ngày, tạo plan và phiếu rà soát phụ đề công khai (nếu có), lưu artifact để tiếp tục xử lý; bỏ qua FFmpeg/TTS/tải nguồn/dựng video và tuyệt đối không đăng. Gói duyệt được nhập theo từng lần chạy thủ công sau khi đã kiểm tra artifact; lịch hằng ngày không thể tự tạo phê duyệt. Preflight chạy trước khi cài các dependency media nặng. Unit test chạy riêng ở CI khi có commit, không làm chậm lịch sản xuất hằng ngày.
- Nếu VieNeu-TTS hoặc speaker mapping lỗi, pipeline dừng sản xuất; không tự hạ chất lượng bằng eSpeak giọng mặc định. Mục tiêu giọng tự nhiên theo từng nhân vật không được thay bằng fallback chất lượng thấp.
- Push commit lên `main` chỉ chạy unit-test CI, không kích hoạt sản xuất video. Workflow sản xuất chỉ chạy theo lịch hằng ngày hoặc khi chạy thủ công; chạy thủ công mặc định không đăng, chỉ đăng khi bật input `publish`. Lịch hằng ngày chỉ đăng khi tất cả cổng kiểm tra đạt.
