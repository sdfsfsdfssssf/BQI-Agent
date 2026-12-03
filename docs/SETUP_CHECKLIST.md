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

## 3. Nội dung nguồn Trung Quốc (điều kiện để viết đúng nội dung)

Hiện tại RSS chỉ phát hiện tiêu đề/chủ đề; nó không lấy transcript video từ Douyin/Kuaishou/Xiaohongshu và không tự dịch nội dung đó. Để tránh bịa lời thoại, pipeline có source inbox:

1. Sao chép `input/source_evidence.example.json` thành `input/source_evidence.json` trên máy chạy agent.
2. Điền đúng tiêu đề RSS cần khớp vào `matched_trend_title`.
3. Điền URL video gốc, nền tảng, cách xác minh, tóm tắt nguồn tối thiểu 120 ký tự.
4. Chỉ dùng `rights_status` là `owned`, `licensed` hoặc `public_domain` khi có căn cứ thực tế.
5. Điền tối thiểu 6 cặp `source_text` / `vietnamese_translation` và mô tả hình ảnh tương ứng.
6. Chỉ đặt `content_verified: true` sau khi đã kiểm tra nguồn và transcript.
7. Để chạy trên GitHub Actions mà không commit transcript, thêm toàn bộ nội dung JSON vào Repository Secret tên `BQI_SOURCE_EVIDENCE_JSON`. Workflow đã truyền secret này vào pipeline mà không in giá trị ra log. Có thể dùng `input/source_evidence.json` khi chạy local; file này đã nằm trong `.gitignore`.

Lưu ý: GitHub secret có giới hạn kích thước. Nếu gói nội dung vượt giới hạn, cần dùng kho lưu trữ riêng tư có quyền truy cập giới hạn. Chỉ đưa vào secret nội dung mà chủ kênh có quyền xử lý.

## 4. Duyệt biên tập có ràng buộc hash và quyền footage

Source inbox chỉ tạo bản nháp. Sau khi có `source_evidence` hợp lệ và bản nháp long/short, tạo mẫu duyệt:

`python -m scripts.create_editorial_approval_template --plan output/plan-YYYY-MM-DD.json --rank 1`

Mở `output/editorial-approval-template.json`, đối chiếu transcript tiếng Trung, bản dịch, sắc thái, lời thoại và hình ảnh ở cả hai định dạng. Chỉ sau khi người biên tập thực sự duyệt, điền `decision: approved`, `reviewer`, `approved_at` theo ISO-8601 có múi giờ, `approved_formats: ["long", "short"]`. Không sửa `script_sha256` hoặc tự tạo quyết định duyệt. Thêm toàn bộ JSON vào GitHub Actions Secret `BQI_EDITORIAL_APPROVAL_JSON`. Pipeline so sánh hash với đúng nội dung kịch bản; nếu tiêu đề hoặc lời thoại thay đổi, gói duyệt bị từ chối. Có thể dùng `input/editorial_approval.json` khi chạy local.

Duyệt kịch bản không đồng nghĩa duyệt quyền footage. Mỗi clip vẫn cần rights review riêng, gồm căn cứ quyền sử dụng, người duyệt, thời điểm, hình ảnh cá nhân, tài sản và nhãn hiệu. Source inbox và approval secret không thay thế giấy phép hoặc xác nhận của chủ kênh.

## 5. Kiểm tra tình trạng

- GitHub Actions chạy kiểm thử trước research/production.
- Nếu chưa có nội dung nguồn/kịch bản/video đạt QC, bước kiểm tra deliverables phải báo BLOCKED và workflow không được coi là đã sản xuất thành công.
- Workflow không hủy lượt chạy đang hoạt động khi có commit mới; thay đổi tiếp theo sẽ được xếp hàng thay vì cắt ngang kiểm thử.
- Báo cáo nằm trong Actions → chọn run → Artifacts.

## Trạng thái giới hạn hiện tại

Các phần có thể tự chuẩn bị trong repository đã được thêm. Không thể tự tạo thay chủ sở hữu: OAuth credentials, API key, quyền sử dụng footage và nội dung/transcript nguồn hợp pháp. Không có cách an toàn để bỏ qua các điều kiện này.
