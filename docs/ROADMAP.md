# BQI Agent – Roadmap

## Phase 1 – Research & planning
- [x] Cấu hình kênh và định hướng nội dung
- [x] Thu thập metadata xu hướng qua RSS công khai
- [x] Chấm điểm và loại trừ chủ đề không phù hợp
- [x] Tạo báo cáo JSON/Markdown
- [x] Lên lịch chạy GitHub Actions hằng ngày (đã xác nhận nhiều lượt chạy thực tế; các lượt hiện tại ở chế độ nghiên cứu khi thiếu nguồn)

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


## Trạng thái vận hành đã đối chiếu — 2026-12-14

- [x] CI trên `main` chạy thành công sau các thay đổi kiểm tra độc lập video dài/Short và xuất bản từng định dạng (hai lượt gần nhất đều `success`).
- [x] Workflow hằng ngày đã chạy thực tế; lượt ngày 2026-12-14 thu thập 56 mục metadata, trong đó 0 mục đạt bộ lọc chủ đề và 0 gói source evidence được chấp nhận.
- [x] Cổng fail-closed đã hoạt động: không cài FFmpeg/TTS, không tạo MP4 và không gọi bước upload khi thiếu đầu vào sản xuất hợp lệ.
- [x] Hai lead Douyin hài công sở đã được xem trực tiếp; cả hai vẫn là `reviewed_candidate_not_authorized` vì không có thao tác tải thông thường hoặc bằng chứng cấp quyền tái sử dụng.
- [x] Cặp MP4 cũ đã qua kiểm tra checksum/giải mã nhưng bị giữ lại vì nội dung có chủ đề tôn giáo, trái bộ lọc kênh hiện tại; ASR chưa được người kiểm tra và không được dùng để dựng.
- [ ] Cải thiện discovery Douyin để trả về các ứng viên phù hợp, có metadata đủ dùng thay vì chỉ dựa vào RSS.
- [ ] Có hai tệp MP4 nguồn riêng biệt, được cung cấp hợp lệ cho video dài và Short; không dùng lại cùng một video/đoạn cảnh cho hai định dạng.
- [ ] Hoàn tất đối chiếu lời thoại tiếng Trung, bản dịch tiếng Việt, người nói/ánh xạ giọng và căn chỉnh hình–tiếng trên footage thực tế.
- [ ] Render hai bản MP4 riêng, chạy QC thực tế và kiểm thử upload private; public publishing vẫn tắt cho đến khi chủ kênh duyệt.

> Lưu ý: trạng thái `success` của workflow nghiên cứu chỉ xác nhận job nghiên cứu và kiểm tra đã hoàn tất; không có nghĩa video đã được dựng hoặc đăng. Lượt chạy 2026-12-14 là `RESEARCH ONLY`, không tạo MP4.
