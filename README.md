# BQI YouTube Autonomous Agent

Nền tảng tự động hóa sản xuất nội dung cho kênh **CHUYỆN SAU 0 GIỜ** (@chuyensau0gio-i5d).

## Mục tiêu
- Mỗi ngày nghiên cứu xu hướng giải trí Việt Nam.
- Lập kế hoạch 1 video dài và 1 YouTube Short.
- Ưu tiên hài hước, phim ngắn, tình huống đời sống và nội dung giải trí phù hợp giới trẻ.
- Loại trừ chính trị, tôn giáo, công nghệ và thời trang.
- Lưu báo cáo để kiểm tra chất lượng và theo dõi tiến độ.

## Trạng thái hiện tại
**Phase 1 – Research & Planning:** đã có mã nguồn RSS và báo cáo; cần xác nhận workflow chạy thành công.

**Phase 2 – Script Studio:** có bộ khung tạo dàn ý video dài/Short; lời thoại vẫn cần biên tập.

**Phase 3 – Production preparation:** tạo phụ đề SRT và manifest kiểm tra quyền sử dụng. Chưa tạo giọng đọc hoặc video hoàn chỉnh; kết xuất và xuất bản vẫn bị khóa khi chưa có duyệt nội dung và tài nguyên có giấy phép.

## Chạy thử trên máy
Yêu cầu Python 3.11+.

```bash
python -m bqi_agent.cli run
```

Báo cáo được lưu trong thư mục `output/`.

## Chạy tự động
GitHub Actions workflow `.github/workflows/daily.yml` chạy lúc 01:00 UTC mỗi ngày (08:00 giờ Việt Nam; 10:00 giờ Nhật Bản). Có thể chạy thủ công trong tab Actions.

## Cấu hình
Chỉnh `config.json` để thay đổi kênh, chủ đề, từ khóa loại trừ và nguồn RSS.

## Bảo vệ bản quyền và tài khoản
- RSS chỉ dùng để phát hiện chủ đề và đọc metadata; không tải hoặc tái sử dụng video của bên thứ ba.
- Chỉ sử dụng video, hình ảnh, nhạc và giọng đọc do chúng ta sở hữu hoặc có giấy phép phù hợp.
- Không né Content ID bằng cách lật hình, đổi tốc độ, đổi cao độ hoặc cắt watermark.
- Chưa bật tự động xuất bản. Chỉ tích hợp YouTube Data API sau khi OAuth được cấu hình an toàn và có bước kiểm tra bản quyền/chất lượng.
- Không lưu API key, OAuth token hoặc mật khẩu trong mã nguồn.

Xem [ROADMAP](docs/ROADMAP.md) để biết các giai đoạn tiếp theo.


## Tạo giọng đọc tiếng Việt (tùy chọn)
Cài Piper TTS và một mô hình giọng đọc tiếng Việt có giấy phép phù hợp. Đặt biến môi trường `PIPER_MODEL_PATH`, sau đó chạy:
```bash
python -m bqi_agent.voice_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format long
```
Hướng dẫn chi tiết: [docs/VOICE.md](docs/VOICE.md). Tệp WAV chỉ được ghi nhận khi thực sự được tạo; đây chưa phải video hoàn chỉnh.
