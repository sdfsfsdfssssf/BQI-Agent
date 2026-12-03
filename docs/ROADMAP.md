# BQI Agent – Roadmap

## Phase 1 – Research & planning
- [x] Cấu hình kênh và định hướng nội dung
- [x] Thu thập metadata xu hướng qua RSS công khai
- [x] Chấm điểm và loại trừ chủ đề không phù hợp
- [x] Tạo báo cáo JSON/Markdown
- [x] Lên lịch chạy GitHub Actions hằng ngày (chưa xác nhận lần chạy đầu tiên)

## Phase 2 – Script studio (đã có bản nền)
- [x] Tạo dàn ý video dài và Short theo từng chủ đề
- [x] Kiểm tra cấu trúc hook, diễn biến và payoff
- [x] Đánh dấu bản nháp chưa được duyệt, không cho phép xuất bản
- [ ] Bổ sung mô hình ngôn ngữ để tạo lời thoại tự nhiên, có kiểm tra đầu ra
- [ ] Kiểm tra trùng lặp giữa các kịch bản qua lịch sử dài hạn

## Phase 3 – Video production (đã có nền chuẩn bị)
- [x] Chuyển đoạn thoại có mốc thời gian thành phụ đề SRT.
- [x] Tạo manifest cho từng video dài/Short, ghi trạng thái giọng đọc, quyền sử dụng và kết xuất.
- [x] Chặn trạng thái sản xuất khi chưa khai báo và xác minh giấy phép tài nguyên.
- [x] Tạo thẻ hình ảnh gốc bằng Pillow làm fallback preview.
- [x] Tích hợp Pixabay API để tìm và tải footage thật, lưu creator/source/license vào manifest.
- [x] Dựng video từ footage thật + voice-over + phụ đề bằng FFmpeg.
- [ ] Chủ kênh cấu hình PIXABAY_API_KEY và xác nhận quyền dùng từng nhóm tư liệu trước khi publish.
- [x] Tích hợp VieNeu-TTS v3 Turbo preset voice Apache-2.0; Piper giữ vai trò fallback.
- [ ] Nghe thử giọng trên artifact thật, điều chỉnh lựa chọn giọng và ngữ điệu trước khi bật public upload.
- [ ] Kiểm tra phát âm và căn chỉnh voice-over với nhịp dựng.
- [ ] Dựng video hoàn chỉnh từ cảnh gốc/tư liệu được cấp phép.
- [ ] QC âm thanh, hình ảnh, phụ đề, thời lượng và định dạng.

## Phase 4 – YouTube integration
- [x] Adapter OAuth chính thức qua YouTube Data API.
- [x] Đọc OAuth refresh token từ biến môi trường/GitHub Actions Secrets, không đưa vào mã nguồn.
- [x] Chặn upload nếu script, quyền tài nguyên hoặc QC chưa đạt; mặc định private.
- [ ] Chủ kênh cấu hình OAuth Secrets và xác nhận tài khoản YouTube.
- [ ] Kiểm thử upload private/unlisted và xác nhận video trên kênh.
- [ ] Chỉ bật public schedule sau khi chủ kênh cho phép rõ ràng.

## Phase 5 – Analytics & optimization
- Thu thập hiệu suất video qua YouTube API.
- Theo dõi CTR, retention, watch time và phản hồi.
- Điều chỉnh ý tưởng dựa trên dữ liệu thực tế.

## Nguyên tắc bắt buộc
Không tải lại hoặc tái sử dụng video bên thứ ba khi chưa có quyền. Không tìm cách né Content ID. Không tự nhận đã sản xuất, đăng hoặc tạo doanh thu nếu chưa có xác nhận từ API.
