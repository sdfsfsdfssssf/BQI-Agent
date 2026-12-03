# BQI YouTube Autonomous Agent

Nền tảng nghiên cứu, lập kế hoạch và hỗ trợ sản xuất nội dung cho kênh **CHUYỆN SAU 0 GIỜ** (@chuyensau0gio-i5d).

## Mục tiêu nội dung
- Mỗi ngày nghiên cứu chủ đề giải trí Trung Quốc có khả năng phù hợp với khán giả trẻ Việt Nam.
- Lập kế hoạch mục tiêu gồm 1 video dài và 1 YouTube Short.
- Ưu tiên hài hước, phim ngắn, tình huống đời sống; loại trừ chính trị, tôn giáo, công nghệ và thời trang.
- Chỉ dùng nội dung nguồn đã được đối chiếu; không tự nhận metadata tìm kiếm là bằng chứng video đã viral.

## Trạng thái và giới hạn hiện tại
- Research: RSS và metadata tìm kiếm công khai của Bilibili chỉ dùng để phát hiện ứng viên. Khi endpoint bị chặn, pipeline không né giới hạn.
- Source verification: bản nháp chỉ được tạo khi gói nguồn có `content_verified: true`, `verification_method`, transcript/segments và URL nguồn phù hợp.
- Translation: Argos Translate có thể tạo bản dịch nháp zh→vi; bản dịch máy cần được biên tập và kiểm tra ngữ nghĩa.
- Editorial: kịch bản cần gói duyệt hash-bound trước production. CI test thành công không có nghĩa video đã được tạo.
- Production: có adapter tạo phụ đề, giọng đọc VieNeu-TTS/Piper, ảnh minh họa gốc và preview MP4 bằng FFmpeg. Adapter Pixabay riêng hỗ trợ ghép footage stock thật; cần đủ một clip cho mỗi cảnh và manifest hợp lệ.
- QC/release: preview không đồng nghĩa video hoàn chỉnh hoặc đủ điều kiện đăng. Release audit kiểm tra script approval, footage, giọng đọc, âm thanh, phụ đề, MP4, OAuth và cài đặt xuất bản.
- Publishing: upload chỉ chạy khi mọi cổng release đạt. Public upload mặc định khóa; không tự bật bằng cách bỏ qua kiểm tra.
- Copyright confirmation: bước xác nhận bản quyền thủ công riêng đã được tắt theo cấu hình chủ sở hữu. Agent vẫn lưu metadata nguồn/giấy phép khi có, nhưng **không xác nhận quyền sở hữu, quyền hình ảnh, quyền tài sản, nhãn hiệu hoặc tính hợp pháp của tài nguyên**. Chủ kênh chịu trách nhiệm có quyền sử dụng phù hợp.

## Giọng đọc nhiều nhân vật
- VieNeu-TTS v3 Turbo được ưu tiên khi package/model khả dụng; Piper là fallback cấu hình riêng.
- Mỗi phân đoạn có trường `speaker` được tổng hợp bằng preset tương ứng nếu có mapping.
- Cấu hình GitHub Actions Secret `BQI_TTS_SPEAKER_MAP_JSON`, ví dụ:
  `{"Nhân vật A":"Mai Anh","Nhân vật B":"Hải Đăng","Người dẫn":"Thái Sơn"}`.
- Tên voice được kiểm tra với `Vieneu.list_preset_voices()`; voice không hợp lệ làm dừng tổng hợp trước khi render. Nhân vật chưa ánh xạ sẽ dùng giọng mặc định và được ghi trong báo cáo.
- CI dùng engine giả để kiểm thử; điều này không thay thế việc xác nhận model TTS thật chạy thành công trên runner production.

## Cài đặt và chạy local
Yêu cầu Python 3.11+ và FFmpeg/ffprobe khi render.
```bash
python -m pip install -r requirements.txt
python -m bqi_agent.cli run
python -m unittest discover -s tests -v
```

Tạo hình minh họa gốc:
```bash
python -m bqi_agent.visuals_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
```

Tạo voice-over:
```bash
python -m bqi_agent.voice_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
```

Render preview minh họa:
```bash
python -m bqi_agent.render_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
```

Render preview bằng footage stock khi đã tải đủ footage, có manifest và WAV:
```bash
python -m bqi_agent.stock_media_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
```

Kiểm tra đúng cú pháp CLI trong `--help` trước khi chạy từng adapter. Xem [hướng dẫn render](docs/RENDERING.md), [footage](docs/REAL_FOOTAGE.md), [voice](docs/VOICE.md) và [cấu hình](docs/SETUP_CHECKLIST.md).

## Nội dung nguồn và bản dịch
Sao chép `input/source_evidence.example.json` thành `input/source_evidence.json` khi chạy local hoặc cung cấp qua GitHub Actions Secret `BQI_SOURCE_EVIDENCE_JSON`. Chỉ đặt `content_verified: true` sau khi đã đối chiếu video gốc với transcript; điền `verification_method` cụ thể và tối thiểu 6 phân đoạn có văn bản nguồn, bản dịch và mô tả hình ảnh đúng cảnh. Không đưa transcript riêng tư vào repository công khai.

## Chạy tự động
Workflow `.github/workflows/daily.yml` được lên lịch lúc 01:00 UTC mỗi ngày (08:00 giờ Việt Nam; 10:00 giờ Nhật Bản). Có thể chạy thủ công trong tab Actions. Workflow tạo báo cáo và artifact; khi thiếu nguồn, duyệt biên tập, media, credentials hoặc QC, video sẽ bị chặn thay vì giả lập thành công.

## Cấu hình YouTube
Cần tạo OAuth credentials thuộc quyền kiểm soát của chủ kênh và thêm các GitHub Actions Secrets:
- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN`

Không gửi token, API key hoặc mật khẩu trong chat, issue, log hay commit. Mặc định public upload bị khóa; chỉ bật sau khi chủ kênh đã kiểm tra nội dung và chủ động cấu hình.

## An toàn nền tảng và tài nguyên
- Không tải hoặc tái sử dụng video của creator trên Douyin, Bilibili, TikTok, YouTube nếu không có quyền phù hợp.
- Không né giới hạn truy cập, Content ID, watermark hoặc hệ thống bảo vệ nền tảng.
- Không tự tạo số liệu, transcript, giấy phép, quyền sử dụng hay kết quả QC.
- Báo cáo Actions là bằng chứng cho lần chạy cụ thể; phải kiểm tra artifact và file MP4 thực tế trước khi coi một video là hoàn thành.
