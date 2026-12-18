# Dựng video preview

Repo có hai đường dựng preview riêng; cả hai tạo MP4 để kiểm tra, không tự biến preview thành bản phát hành.

## 1. Preview từ ảnh minh họa gốc
Renderer `bqi_agent.render` ghép ảnh PNG gốc theo cảnh, thêm chuyển động Ken Burns nhẹ, WAV nếu có và phụ đề SRT nhúng trong MP4. Nếu có voice, thời lượng cảnh và cue phụ đề được scale theo thời lượng WAV.

```bash
python -m bqi_agent.visuals_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
python -m bqi_agent.render_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
```

Ảnh minh họa gốc không phải footage thật và không được mô tả như cảnh quay gốc của nguồn xu hướng.

## 2. Adapter preview từ footage stock
Các module `bqi_agent.stock_media` và `bqi_agent.render_stock` hỗ trợ tìm/tải clip Pixabay và ghép clip theo từng cảnh với WAV/SRT. Stock renderer đọc manifest `stock-footage-manifest.json` do stock-media adapter tạo. Hiện phần này chưa có CLI/workflow end-to-end; cần tích hợp và chạy thử trên runner trước khi bật sản xuất tự động hằng ngày.

Stock preview yêu cầu một clip cho mỗi cảnh, manifest xác định nguồn Pixabay/license, file local tồn tại, voice WAV và phụ đề SRT. Nếu thiếu bất kỳ điều kiện nào, renderer phải dừng thay vì tự chèn ảnh/clip không liên quan.

## 3. Xử lý phụ đề cháy sẵn trong footage nguồn

Renderer footage nguồn có bộ lọc `delogo` tùy chọn để làm mờ/nội suy một vùng phụ đề Trung Quốc đã bị ghi cứng vào hình. Bộ lọc **không tự nhận diện chữ bằng OCR** và không bảo đảm xóa sạch mọi nền/chữ; người vận hành phải xem frame mẫu và hiệu chỉnh vùng cho từng video. Không bật mặc định để tránh làm hỏng nội dung hình.

Đặt `BQI_SOURCE_SUBTITLE_REGION` theo tọa độ chuẩn hóa `x,y,w,h` (mỗi giá trị 0..1), tính trên khung hình đầu ra sau crop/scale. Ví dụ vùng thấp chiếm 90% chiều ngang và 14% chiều cao:

```bash
export BQI_SOURCE_SUBTITLE_REGION="0.05,0.82,0.90,0.14"
```

- `x,y`: góc trên-trái của vùng.
- `w,h`: chiều rộng và chiều cao vùng.
- Không đặt biến nếu phụ đề không cháy sẵn hoặc vị trí thay đổi liên tục.
- `delogo` làm mờ vùng, không phải xóa chữ bằng AI/inpainting; kiểm tra thủ công là bắt buộc.
- Manifest ghi rõ `manual_delogo_mask` hoặc `not_configured`. Technical QC hiện không thể xác nhận chữ Trung Quốc đã biến mất khỏi pixel hình ảnh.


## Công cụ
- Ubuntu: `sudo apt-get update && sudo apt-get install -y ffmpeg`
- macOS: `brew install ffmpeg`
- Windows: cài bản FFmpeg phù hợp và thêm thư mục `bin` vào PATH.

## Kiểm tra sau render
Dùng FFprobe để xác nhận MP4 có video stream, audio stream, thời lượng hợp lệ, độ phân giải đúng định dạng ngang/dọc và phụ đề nhúng. Mở file bằng trình phát video để nghe thử, xem phụ đề và kiểm tra đồng bộ lời thoại/hình ảnh. Unit tests và CI không chứng minh model TTS, footage API hoặc render production đã chạy thành công trong ngày đó.

Preview không tự được duyệt để upload. Release audit còn kiểm tra phê duyệt kịch bản, media, giọng đọc, QC, OAuth và cài đặt xuất bản. Cổng xác nhận bản quyền thủ công riêng đã tắt theo cấu hình chủ sở hữu; điều đó không xác nhận quyền sử dụng tài nguyên.
