# BQI-Agent – cấu hình để tự động tạo video dài, Short và đăng YouTube

Workflow đã được nối thành một luồng có dự phòng nghiên cứu (Google News → Bing News → GDELT) và footage (Pixabay → Pexels): nghiên cứu → đối chiếu source evidence → tạo kịch bản long/short → tạo giọng VieNeu theo nhân vật → tìm footage Pixabay theo từng cảnh → dựng MP4 ngang/dọc → nhúng phụ đề → technical QC → release audit → upload YouTube.

Các thông tin xác thực thuộc chủ tài khoản không thể tự sinh hoặc tự cấp quyền thay chủ sở hữu. Không gửi khóa trong ChatGPT, issue, commit hoặc log.

## 1. GitHub Actions Secrets bắt buộc

Mở repository `BQI-Agent` → Settings → Secrets and variables → Actions → New repository secret.

| Secret | Dùng để |
|---|---|
| `BQI_SOURCE_EVIDENCE_JSON` | Gói transcript tiếng Trung, bản dịch tiếng Việt do người cung cấp, mô tả hình ảnh từng cảnh, URL và phương pháp xác minh nội dung |
| `PIXABAY_API_KEY` | Nhà cung cấp footage chính; tùy chọn nhưng khuyến nghị |
| `PEXELS_API_KEY` | Nhà cung cấp footage dự phòng nếu Pixabay lỗi/không có kết quả; tùy chọn |
| `BQI_TTS_SPEAKER_MAP_JSON` | Ánh xạ mỗi nhãn nhân vật sang preset VieNeu riêng |
| `YOUTUBE_CLIENT_ID` | OAuth YouTube |
| `YOUTUBE_CLIENT_SECRET` | OAuth YouTube |
| `YOUTUBE_REFRESH_TOKEN` | OAuth YouTube |

`BQI_EDITORIAL_APPROVAL_JSON` vẫn được hỗ trợ như lựa chọn duyệt hash-bound thủ công; workflow tự động dùng deterministic quality gate khi được chủ kênh bật. Bản dịch máy Argos chưa qua người kiểm tra sẽ không được tự động duyệt.

## 2. Source evidence

Sao chép `input/source_evidence.example.json` thành `input/source_evidence.json` và điền gói nội dung cho trend tương ứng. Trước khi lưu vào GitHub Secrets, chạy `python scripts/validate_source_evidence.py input/source_evidence.json`; chỉ đưa lên khi hiện `VALID SOURCE EVIDENCE`. Bắt buộc:
- `matched_trend_title` hoặc `matched_trend_url` khớp chính xác mục trend được thu thập.
- `source_url` HTTPS, `platform`, `working_title_vi`.
- `content_verified: true` chỉ sau khi đã đối chiếu video gốc và transcript; ghi `verification_method`.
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

## 5. Footage và xác nhận bản quyền

Footage Pixabay là stock video, **không phải video gốc trên Douyin/Bilibili**. Mỗi cảnh phải có clip stock phù hợp; cảnh không tìm được footage sẽ bị chặn, không thay bằng ảnh minh họa chung chung. Cổng xác nhận bản quyền thủ công riêng đã tắt theo cấu hình chủ kênh; metadata giấy phép được lưu để truy vết nhưng pipeline không xác nhận quyền sở hữu, quyền hình ảnh, nhãn hiệu hoặc sự cho phép cho mọi mục đích.

## 6. Lịch và kiểm tra

- Workflow chạy hằng ngày lúc 01:00 UTC (08:00 Việt Nam, 10:00 Nhật Bản) và có thể chạy thủ công trong Actions.
- Mục tiêu: 1 video dài ngang + 1 Short dọc mỗi ngày.
- Nếu thiếu source evidence, bản dịch do người cung cấp, footage đủ cảnh, speaker map, MP4/QC hoặc OAuth, hệ thống sẽ báo BLOCKED và không đăng.
- Xem MP4 và báo cáo tại Actions → run mới nhất → Artifacts.
- Upload có lưu trạng thái trước khi gọi API; nếu kết quả không rõ, hệ thống yêu cầu đối chiếu YouTube Studio thay vì tự upload lại và gây trùng.

Không có cách hợp lệ để tự tạo thay chủ sở hữu OAuth token, API key hoặc bằng chứng nội dung nguồn.


## Chế độ chạy an toàn
- Nếu `BQI_SOURCE_EVIDENCE_JSON` thiếu hoặc không phải JSON object hợp lệ, workflow chỉ chạy nghiên cứu và báo cáo; không cài mô hình sản xuất không cần thiết, không dựng hoặc đăng.
- Push commit lên `main` không tự đăng công khai. Lịch hằng ngày được phép đăng khi tất cả cổng kiểm tra đạt; chạy thủ công mặc định không đăng, chỉ đăng khi bật input `publish`.
