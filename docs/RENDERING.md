# Dựng video preview

Repo có hai đường dựng preview khác nhau. Cả hai đều tạo file MP4 để kiểm tra, không tự động biến preview thành bản phát hành.

## 1. Preview từ ảnh minh họa gốc
Renderer `bqi_agent.render` ghép ảnh PNG gốc theo cảnh, thêm chuyển động Ken Burns nhẹ, WAV nếu có và phụ đề SRT nhúng trong MP4. Nếu có voice, thời lượng cảnh và cue phụ đề được scale theo thời lượng WAV.

```bash
python -m bqi_agent.visuals_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
python -m bqi_agent.render_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
```

Ảnh minh họa gốc không phải footage thật và không được mô tả như cảnh quay gốc của nguồn xu hướng.

## 2. Preview từ footage stock
Stock renderer `bqi_agent.render_stock` ghép clip Pixabay thật theo từng cảnh, WAV và SRT. Cần tải đủ clip và có `visuals-manifest.json` đúng schema trước khi chạy. Kiểm tra CLI hiện tại bằng:

```bash
python -m bqi_agent.stock_media_cli --help
```

Stock preview yêu cầu một clip cho mỗi cảnh, manifest xác định nguồn Pixabay/license, các file local tồn tại, voice WAV và phụ đề SRT. Nếu thiếu bất kỳ điều kiện nào, renderer phải dừng thay vì tự chèn ảnh/clip không liên quan.

## Công cụ
- Ubuntu: `sudo apt-get update && sudo apt-get install -y ffmpeg`
- macOS: `brew install ffmpeg`
- Windows: cài bản FFmpeg phù hợp và thêm thư mục `bin` vào PATH.

## Kiểm tra sau render
Dùng FFprobe để xác nhận MP4 có video stream, audio stream, thời lượng hợp lệ, độ phân giải đúng định dạng ngang/dọc và phụ đề nhúng. Mở file bằng trình phát video để nghe thử, xem phụ đề và kiểm tra đồng bộ lời thoại/hình ảnh. Unit tests và CI không chứng minh model TTS, footage API hoặc render production đã chạy thành công trong ngày đó.

Preview không tự được duyệt để upload. Release audit còn kiểm tra phê duyệt kịch bản, media, giọng đọc, QC, OAuth và cài đặt xuất bản. Cổng xác nhận bản quyền thủ công riêng đã tắt theo cấu hình chủ sở hữu; điều đó không xác nhận quyền sử dụng tài nguyên.
