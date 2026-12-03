# BQI-Agent – danh sách cấu hình để chạy thật

Mã nguồn có thể chuẩn bị tự động, nhưng các thông tin xác thực thuộc chủ tài khoản không thể tự sinh hoặc tự cấp quyền thay chủ sở hữu. Không gửi các khóa này trong ChatGPT, issue, commit hoặc log.

## 1. YouTube OAuth (bắt buộc để upload)

1. Mở Google Cloud Console, tạo/chọn project do chủ kênh quản lý.
2. Enable **YouTube Data API v3**.
3. Tạo OAuth Client ID loại **Desktop app**, tải JSON về máy.
4. Cài dependencies và chạy:
   `python -m scripts.generate_youtube_oauth --client-secrets client_secret.json`
5. Trên máy, mở file `.env.youtube` và sao chép riêng ba giá trị vào GitHub → Settings → Secrets and variables → Actions → New repository secret:
   - `YOUTUBE_CLIENT_ID`
   - `YOUTUBE_CLIENT_SECRET`
   - `YOUTUBE_REFRESH_TOKEN`
6. Không bật public upload cho tới khi đã kiểm tra video. Mặc định chỉ upload private.

## 2. Pixabay API (cần nếu muốn tự tìm footage stock)

1. Tạo tài khoản và API key tại https://pixabay.com/api/docs/.
2. Thêm GitHub Actions Secret `PIXABAY_API_KEY`.
3. Pixabay footage không phải video gốc viral Trung Quốc. Phải kiểm tra quyền từng clip, người xuất hiện, tài sản, nhãn hiệu và điều khoản hiện hành. Không tự đánh dấu quyền đã được duyệt.

## 3. Khám phá chủ đề video Trung Quốc

- Pipeline tìm kiếm metadata qua Google News RSS tiếng Trung và endpoint tìm kiếm công khai của Bilibili.
- Cấu hình các từ khóa trong `bilibili_queries` ở `config.json`; có thể thay đổi theo hướng nội dung của kênh.
- Kết quả Bilibili gồm tiêu đề, tác giả, URL, lượt xem hiển thị và thời lượng khi API cung cấp. Đây chỉ là metadata tìm kiếm, không chứng minh video đang viral, không cung cấp transcript và không cấp quyền tải/dùng lại.
- Endpoint công khai có thể thay đổi hoặc giới hạn truy cập; nếu bị từ chối, RSS vẫn chạy và pipeline không tự coi lỗi truy vấn là bằng chứng nội dung.

## 4. Nội dung nguồn và bản dịch

RSS/Bilibili chỉ phát hiện ứng viên; chúng không tự lấy transcript video. Với tối đa 3 ứng viên Bilibili, pipeline thử lấy phụ đề công khai (không đăng nhập/né giới hạn). Source inbox nhận transcript, bản dịch và mô tả cảnh; gói nguồn phải có `content_verified: true` cùng `verification_method` sau khi đối chiếu video gốc:

1. Sao chép `input/source_evidence.example.json` thành `input/source_evidence.json` khi chạy local; hoặc dùng JSON làm giá trị của Repository Secret `BQI_SOURCE_EVIDENCE_JSON` trên GitHub Actions.
2. Điền `matched_trend_title` đúng nguyên văn tiêu đề trend; hoặc `matched_trend_url` đúng URL của mục trend. Một trong hai phải khớp chính xác để gắn gói vào trend.
3. Điền URL video gốc HTTPS, `platform`, `source_language` và `working_title_vi` (10–90 ký tự).
4. Bắt buộc đặt `content_verified: true` chỉ sau khi đã đối chiếu video gốc và transcript; ghi rõ `verification_method`. Pipeline vẫn giữ bước kiểm tra nội dung nguồn.
5. Điền ít nhất 6 phân đoạn gồm `source_text` tiếng Trung và `visual_description` mô tả đúng cảnh. `vietnamese_translation` có thể để trống để Argos Translate tạo bản nháp; bản dịch người cung cấp sẽ được giữ nguyên.
6. Bước xác nhận bản quyền thủ công, xác nhận theo từng clip và biến `BQI_STOCK_RIGHTS_CONFIRMED` đã được loại khỏi cổng phát hành. Việc tắt bước xác nhận không phải kết luận rằng nội dung không có bản quyền hoặc được phép sử dụng.
7. Bản dịch máy vẫn cần duyệt ngữ nghĩa, tên riêng, sắc thái, người nói và sự khớp giữa lời thoại với cảnh. Duyệt biên tập vẫn bắt buộc.
8. Không đưa transcript hoặc dữ liệu có bản quyền vào repository công khai. Dùng `BQI_SOURCE_EVIDENCE_JSON` secret nếu nội dung không được phép công khai; workflow không in giá trị secret ra log.

Lưu ý: GitHub secret có giới hạn kích thước. Nếu gói nội dung vượt giới hạn, cần dùng kho lưu trữ riêng tư có quyền truy cập giới hạn. Chỉ đưa vào secret nội dung mà chủ kênh có quyền xử lý.

## 5. Duyệt biên tập có ràng buộc hash và quyền footage

Source inbox chỉ tạo bản nháp. Sau khi có `source_evidence` hợp lệ và bản nháp long/short, tạo mẫu duyệt:

`python -m scripts.create_editorial_approval_template --plan output/plan-YYYY-MM-DD.json --rank 1`

Mở `output/editorial-approval-template.json`, đối chiếu transcript tiếng Trung, bản dịch, sắc thái, lời thoại và hình ảnh ở cả hai định dạng. Chỉ sau khi người biên tập thực sự duyệt, điền `decision: approved`, `reviewer`, `approved_at` theo ISO-8601 có múi giờ, `approved_formats: ["long", "short"]`. Không sửa `script_sha256` hoặc tự tạo quyết định duyệt. Thêm toàn bộ JSON vào GitHub Actions Secret `BQI_EDITORIAL_APPROVAL_JSON`. Pipeline so sánh hash với đúng nội dung kịch bản; nếu tiêu đề hoặc lời thoại thay đổi, gói duyệt bị từ chối. Có thể dùng `input/editorial_approval.json` khi chạy local.

Cổng xác nhận bản quyền riêng đã được tắt theo yêu cầu. Pipeline vẫn lưu metadata nhà cung cấp/giấy phép nếu có, nhưng không đánh giá hay xác nhận tình trạng pháp lý của từng clip. Người vận hành chịu trách nhiệm về quyền sử dụng và tuân thủ điều khoản nền tảng.

## 6. Kiểm tra tình trạng

- GitHub Actions chạy kiểm thử trước research/production.
- Nếu chưa có nội dung nguồn/kịch bản/video đạt QC, bước kiểm tra deliverables phải báo BLOCKED và workflow không được coi là đã sản xuất thành công.
- Khi có commit mới, lượt chạy mới nhất sẽ thay thế lượt chạy cũ cùng nhóm để tránh bị kẹt sau một lượt chạy lỗi.
- Báo cáo nằm trong Actions → chọn run → Artifacts.

## Trạng thái giới hạn hiện tại

Các phần có thể tự chuẩn bị trong repository đã được thêm. Không thể tự tạo thay chủ sở hữu: OAuth credentials, API key, quyền sử dụng footage và nội dung/transcript nguồn hợp pháp. Không có cách an toàn để bỏ qua các điều kiện này.


## 7. Cài phụ thuộc production

- Research/CI cơ bản chỉ cài `requirements.txt`.
- Khi có `BQI_SOURCE_EVIDENCE_JSON`, workflow cài `requirements-translation.txt` và tải mô hình Argos zh→vi; thư mục mô hình được cache giữa các lượt chạy. Bước xác minh nội dung nguồn vẫn hoạt động; cổng xác nhận bản quyền riêng đã được tắt.
- Khi cả `BQI_SOURCE_EVIDENCE_JSON` và `BQI_EDITORIAL_APPROVAL_JSON` đã có, workflow mới cài thêm `requirements-production.txt` (VieNeu-TTS).
- Khi chạy local, cài `python -m pip install -r requirements-translation.txt`, sau đó chạy `python scripts/install_translation_model.py`; TTS production cài riêng bằng `python -m pip install -r requirements-production.txt`.
