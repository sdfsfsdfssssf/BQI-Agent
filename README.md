# BQI YouTube Autonomous Agent

Nền tảng tự động hóa sản xuất nội dung cho kênh **CHUYỆN SAU 0 GIỜ** (@chuyensau0gio-i5d).

## Mục tiêu
- Mỗi ngày nghiên cứu xu hướng giải trí Việt Nam.
- Lập kế hoạch 1 video dài và 1 YouTube Short.
- Ưu tiên hài hước, phim ngắn, tình huống đời sống và nội dung giải trí phù hợp giới trẻ.
- Loại trừ chính trị, tôn giáo, công nghệ và thời trang.

## Trạng thái hiện tại
- Research & planning: thu thập metadata RSS và lập báo cáo.
- Script studio: tạo dàn ý cho video dài và Short; lời thoại cần biên tập.
- Production preparation: tạo SRT, manifest, và thẻ hình ảnh gốc cho từng cảnh.
- Piper TTS: có adapter tùy chọn; cần mô hình giọng tiếng Việt có giấy phép phù hợp.
- Chưa tạo video hoàn chỉnh và chưa bật xuất bản YouTube.

## Tạo thẻ hình ảnh gốc

Cài dependencies:
```bash
python -m pip install -r requirements.txt
```

Tạo ảnh cho từng cảnh:
```bash
python -m bqi_agent.visuals_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
```

Hướng dẫn: [docs/VISUALS.md](docs/VISUALS.md).

## Chạy thử trên máy
Yêu cầu Python 3.11+.
```bash
python -m bqi_agent.cli run
```

## Chạy tự động
GitHub Actions workflow `.github/workflows/daily.yml` chạy lúc 01:00 UTC mỗi ngày (08:00 giờ Việt Nam; 10:00 giờ Nhật Bản). Chạy thủ công trong tab Actions.

## Bảo vệ bản quyền và tài khoản
- RSS chỉ dùng để phát hiện chủ đề và đọc metadata; không tải hoặc tái sử dụng video của bên thứ ba.
- Chỉ sử dụng video, hình ảnh, nhạc và giọng đọc do chúng ta sở hữu hoặc có giấy phép phù hợp.
- Không né Content ID bằng cách lật hình, đổi tốc độ, đổi cao độ hoặc cắt watermark.
- Chưa bật tự động xuất bản. Chỉ tích hợp YouTube Data API sau khi OAuth được cấu hình an toàn và có bước kiểm tra bản quyền/chất lượng.
- Không lưu API key, OAuth token hoặc mật khẩu trong mã nguồn.

Xem [ROADMAP](docs/ROADMAP.md) để biết các giai đoạn tiếp theo.
