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

## Phase 3 – Video production
- Ưu tiên nội dung gốc: kịch bản, hình ảnh/hoạt họa tự tạo hoặc tư liệu có giấy phép.
- Tạo voice-over, phụ đề, dựng video bằng công cụ mã nguồn mở.
- QC âm thanh, hình ảnh, phụ đề, thời lượng và định dạng.

## Phase 4 – YouTube integration
- OAuth chính thức qua YouTube Data API.
- Lưu token trong GitHub Actions Secrets, không đưa vào mã nguồn.
- Upload ở chế độ private/unlisted trước khi bật public schedule.
- Chỉ tự động xuất bản khi chủ kênh đã cấu hình và kiểm thử đầy đủ.

## Phase 5 – Analytics & optimization
- Thu thập hiệu suất video qua YouTube API.
- Theo dõi CTR, retention, watch time và phản hồi.
- Điều chỉnh ý tưởng dựa trên dữ liệu thực tế.

## Nguyên tắc bắt buộc
Không tải lại hoặc tái sử dụng video bên thứ ba khi chưa có quyền. Không tìm cách né Content ID. Không tự nhận đã sản xuất, đăng hoặc tạo doanh thu nếu chưa có xác nhận từ API.
