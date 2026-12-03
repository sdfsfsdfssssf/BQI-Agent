# Footage stock và dữ liệu nguồn

## Provider hiện có
Adapter đầu tiên dùng Pixabay official video API. Adapter lưu creator, source page, API video ID, license label, kích thước, thời lượng và đường dẫn file trong manifest.

- API docs: https://pixabay.com/api/docs/
- License summary: https://pixabay.com/service/license-summary/
- Cấu hình GitHub Actions Secret: `PIXABAY_API_KEY`

API metadata/giấy phép của provider không phải xác nhận toàn diện cho mọi quyền có thể phát sinh trong một clip. Agent giữ metadata để truy vết; chủ kênh cần tự bảo đảm có quyền sử dụng phù hợp với mục đích và khu vực phát hành.

## Phân biệt footage stock và video gốc xu hướng
Footage stock là video tư liệu có thể được cấp phép, không phải video viral gốc đang được phân tích. Không tải hoặc đăng lại video Douyin, Bilibili, TikTok, YouTube hay creator khác nếu không có giấy phép hoặc sự cho phép phù hợp.

Không dùng footage không liên quan chỉ để lấp cảnh. Nếu không tìm được clip phù hợp cho một cảnh, cảnh đó phải được báo thiếu và video không đạt release gate.

## Xác nhận bản quyền
Theo cấu hình của chủ sở hữu, bước xác nhận bản quyền thủ công riêng và biến `BQI_STOCK_RIGHTS_CONFIRMED` đã được loại khỏi cổng phát hành. Pipeline không yêu cầu `rights_review` theo từng clip và không dùng cờ xác nhận bản quyền để quyết định release.

Việc tắt bước xác nhận **không phải** kết luận rằng tài nguyên không có bản quyền, được phép dùng thương mại, hoặc đã có đầy đủ quyền hình ảnh/tài sản/nhãn hiệu. Pipeline có thể lưu metadata license/attribution do provider cung cấp, nhưng không đưa ra ý kiến pháp lý hay tự xác minh các quyền bổ sung. Chủ kênh chịu trách nhiệm về quyền sử dụng và tuân thủ điều khoản provider/nền tảng.

## Điều kiện kỹ thuật cho stock preview
Stock renderer yêu cầu:
- Manifest có `asset_origin: licensed_stock_video_api`.
- Có đúng một asset cho mỗi cảnh trong kịch bản.
- Tất cả clip tồn tại tại `local_path`.
- Provider và license label khớp adapter Pixabay hiện tại.
- Có voice WAV và phụ đề SRT.
- FFmpeg render được MP4 có hình, âm thanh và phụ đề nhúng.

Đây là điều kiện kỹ thuật của preview, không phải chứng nhận pháp lý hoặc phê duyệt biên tập.
