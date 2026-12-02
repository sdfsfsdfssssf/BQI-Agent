# BQI Agent – Roadmap

## Phase 1 – Research & planning (đang triển khai)
- [x] Cấu hình kênh và định hướng nội dung
- [x] Thu thập metadata xu hướng qua RSS công khai
- [x] Chấm điểm và loại trừ chủ đề không phù hợp
- [x] Tạo báo cáo JSON/Markdown
- [ ] Xác nhận workflow chạy thành công trên GitHub Actions

## Phase 2 – Script studio
- Tạo dàn ý video dài và kịch bản Short bằng mô hình AI có cấu hình.
- Kiểm tra trùng lặp, thông tin sai lệch, ngôn ngữ và cấu trúc hook.
- Lưu nguồn tham khảo và checklist quyền sử dụng.

## Phase 3 – Video production
- Ưu tiên nội dung gốc: kịch bản, hình ảnh/hoạt họa tự tạo hoặc tư liệu có giấy phép.
- Tạo voice-over, phụ đề, dựng video bằng công cụ mã nguồn mở.
- QC âm thanh, hình ảnh, phụ đề, thời lượng và định dạng.

## Phase 4 – YouTube integration
- OAuth chính thức qua YouTube Data API.
- Lưu token trong GitHub Actions Secrets, không đưa vào mã nguồn.
- Upload ở chế độ private/unlisted trước khi bật public schedule.
- Chỉ tự động xuất bản khi người sở hữu kênh đã cấu hình và kiểm thử đầy đủ.

## Phase 5 – Analytics & optimization
- Thu thập hiệu suất video qua YouTube API.
- Theo dõi CTR, retention, watch time và phản hồi.
- Điều chỉnh ý tưởng dựa trên dữ liệu thực tế.

## Nguyên tắc bắt buộc
Không tải lại hoặc tái sử dụng video bên thứ ba khi chưa có quyền. Không tìm cách né Content ID. Không tự nhận đã sản xuất, đăng hoặc tạo doanh thu nếu chưa có xác nhận từ API.
