# BQI YouTube Autonomous Agent

Nền tảng tự động hóa sản xuất nội dung cho kênh **CHUYỆN SAU 0 GIỜ** (@chuyensau0gio-i5d).

## Mục tiêu
- Mỗi ngày nghiên cứu xu hướng giải trí Việt Nam.
- Lập kế hoạch 1 video dài và 1 YouTube Short.
- Ưu tiên hài hước, phim ngắn, tình huống đời sống và nội dung giải trí phù hợp giới trẻ.
- Loại trừ chính trị, tôn giáo, công nghệ và thời trang.

## Trạng thái hiện tại
- Research & planning: thu thập metadata RSS tiếng Trung/Việt và metadata tìm kiếm công khai từ Bilibili để phát hiện ứng viên chủ đề; các metadata này không được xem là nội dung video đã xác minh hoặc bảng xếp hạng xu hướng chính thức.
- Editorial gate: tạo bản nháp từ source inbox do chủ kênh cung cấp; không cần lượt xác minh nguồn tự động riêng. Bản nháp không tự chứng minh độ chính xác hoặc quyền sử dụng.
- Script studio: chỉ mở khi có bằng chứng nội dung nguồn; bản dịch phải được đối chiếu ngữ nghĩa và người biên tập kiểm tra trước phát hành.
- Production: hỗ trợ footage thật từ Pixabay API, dựng MP4 ngang/dọc bằng FFmpeg; thẻ minh họa chỉ là phương án preview khi chưa có API footage.
- Voice-over: ưu tiên VieNeu-TTS v3 Turbo (giọng preset tiếng Việt tự nhiên, Apache-2.0); Piper chỉ là fallback.
- Voice-over: workflow tải mô hình Piper tiếng Việt Vais1000 (MIT) và tạo WAV nếu model/CLI sẵn sàng.
- Technical QC: FFprobe kiểm tra codec, độ phân giải, thời lượng, tỷ lệ khung hình và âm thanh.
- YouTube: có bước upload tự động qua OAuth; chỉ chạy khi release audit, quyền sử dụng và technical QC đạt. Mặc định private; công khai cần biến BQI_ALLOW_PUBLIC_UPLOAD=YES.
- Bộ duyệt hiện tại là quy tắc cố định, chưa đánh giá ngữ nghĩa/hài hước như biên tập viên con người; cần tiếp tục nâng cấp trước khi tin cậy hoàn toàn.

## Footage thật và giọng đọc tự nhiên

- Cấu hình GitHub Actions Secret `PIXABAY_API_KEY` để tìm/tải footage thật qua Pixabay API.
- Cấu hình Repository Variable `BQI_STOCK_RIGHTS_CONFIRMED=YES` chỉ sau khi đã đọc điều khoản Pixabay và xác nhận clip được chọn không vi phạm quyền hình ảnh, nhãn hiệu hoặc tài sản của bên thứ ba.
- Release audit chặn upload nếu không có footage thật cho mọi cảnh hoặc chưa xác nhận quyền sử dụng.
- VieNeu-TTS v3 Turbo được cài từ package `vieneu`; preset mặc định `Thái Sơn` (nam miền Nam, chất giọng kể chuyện). Có thể đổi bằng biến `BQI_TTS_VOICE`.
- Xem [hướng dẫn footage và quyền sử dụng](docs/REAL_FOOTAGE.md).


### Giọng đọc nhiều nhân vật (VieNeu-TTS v3.3.0)

- Mỗi phân đoạn có trường `speaker` sẽ được tổng hợp bằng preset tương ứng; các phân đoạn được ghép theo đúng thứ tự kịch bản với khoảng nghỉ ngắn.
- Cấu hình GitHub Actions Secret `BQI_TTS_SPEAKER_MAP_JSON` dưới dạng JSON object, ví dụ:
  `{"Nhân vật A":"Mai Anh","Nhân vật B":"Hải Đăng","Người dẫn":"Thái Sơn"}`.
- Tên giọng phải khớp chính xác voice ID do `Vieneu.list_preset_voices()` trả về. Agent kiểm tra cả giọng mặc định lẫn mọi giọng nhân vật trước khi tổng hợp; cấu hình sai sẽ dừng sớm và báo danh sách preset hợp lệ.
- Nếu không khai báo map cho nhân vật, agent dùng giọng mặc định và ghi rõ các nhân vật chưa được ánh xạ trong manifest. Đây là chế độ một giọng, không được xem là lồng tiếng đa nhân vật hoàn chỉnh.
- Kiểm thử CI dùng engine giả để xác nhận mapping và không tải model TTS nặng trong bước research-only.

## Tạo thẻ hình ảnh gốc

Cài dependencies:
```bash
python -m pip install -r requirements.txt
```

Tạo ảnh cho từng cảnh:
```bash
python -m bqi_agent.visuals_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
```

Hướng dẫn: [docs/VISUALS.md](docs/VISUALS.md), [docs/RENDERING.md](docs/RENDERING.md), [docs/QUALITY_CONTROL.md](docs/QUALITY_CONTROL.md), [docs/YOUTUBE_UPLOAD.md](docs/YOUTUBE_UPLOAD.md).

## Tiếp nhận transcript và bản dịch nguồn

Có thể cung cấp gói nội dung nguồn qua `BQI_SOURCE_EVIDENCE_JSON` (hoặc `input/source_evidence.json` khi chạy local), dựa trên mẫu `input/source_evidence.example.json`. Pipeline ghép gói với trend theo tiêu đề hoặc URL chính xác; không chạy lượt xác minh nguồn/phụ đề riêng. Gói đầu vào chỉ tạo bản nháp, không phải chứng nhận độ chính xác hay quyền sử dụng. Nếu thiếu bản dịch Việt, Argos Translate cục bộ tạo bản dịch máy zh→vi; bản dịch máy vẫn cần duyệt biên tập. Xem [hướng dẫn cấu hình còn thiếu](docs/SETUP_CHECKLIST.md).

## Chạy thử trên máy
Yêu cầu Python 3.11+.
```bash
python -m pip install -r requirements.txt
python -m bqi_agent.cli run
```

## Chạy tự động
GitHub Actions workflow `.github/workflows/daily.yml` chạy lúc 01:00 UTC mỗi ngày (08:00 giờ Việt Nam; 10:00 giờ Nhật Bản). Chạy thủ công trong tab Actions.

## Kết quả tự động
GitHub Actions tạo báo cáo nghiên cứu và chẩn đoán thành artifact. Chỉ có video preview khi nội dung nguồn, kịch bản, giọng đọc và tư liệu vượt qua các cổng kiểm tra. Xem [Actions](https://github.com/sdfsfsdfssssf/BQI-Agent/actions).

## Bảo vệ bản quyền và tài khoản
- RSS và kết quả Bilibili chỉ dùng để phát hiện ứng viên; không tải hoặc tái sử dụng video của bên thứ ba.
- Chỉ sử dụng video, hình ảnh, nhạc và giọng đọc do chúng ta sở hữu hoặc có giấy phép phù hợp.
- Không né Content ID bằng cách lật hình, đổi tốc độ, đổi cao độ hoặc cắt watermark.
- Không bật tự động xuất bản công khai. Upload adapter chỉ hoạt động khi OAuth Secrets, trạng thái duyệt kịch bản, rights preflight và technical QC đều đạt; mặc định private.
- Không lưu API key, OAuth token hoặc mật khẩu trong mã nguồn.

Xem [ROADMAP](docs/ROADMAP.md) để biết các giai đoạn tiếp theo.


### Bilibili search fallback and runner tools

The research adapter first queries the categorized video-search endpoint. If the hosted runner receives HTTP 412, it makes one request to Bilibili's all-search endpoint and extracts only the `video` result group. It does not loop against a blocked endpoint or attempt to bypass platform access controls. Both paths return discovery metadata only; transcript/content and reuse rights remain unverified. FFmpeg and ffprobe are installed on every daily runner so a later production job does not silently proceed without required media tools.
