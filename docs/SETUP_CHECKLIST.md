# BQI-Agent – cấu hình để tự động tạo video dài, Short và đăng YouTube

Workflow sản xuất footage chỉ nhận Douyin. Khâu media có ba phương thức theo thứ tự: (1) tệp do chủ sở hữu cung cấp qua `provided_media_path`; (2) video đã được chủ sở hữu cấp quyền, upload thành GitHub Release asset công khai trong repository BQI-Agent và khai báo `github_release_asset` kèm SHA-256; (3) yt-dlp với extractor Douyin công khai. Cả hai đều yêu cầu `download_authorized: true` và `download_authorization_basis`; không dùng cookie/proxy, downloader private API hoặc vượt kiểm soát truy cập. Tệp do chủ sở hữu cung cấp phải nằm trong workspace của runner, có đường dẫn tương đối an toàn và định dạng video hỗ trợ. Khi dùng GitHub Actions, tệp phải được đưa vào workspace của lần chạy đó; chỉ khai báo đường dẫn trong JSON secret không thể tự tải tệp lên runner.

Các thông tin xác thực thuộc chủ tài khoản không thể tự sinh hoặc tự cấp quyền thay chủ sở hữu. Không gửi khóa trong ChatGPT, issue, commit hoặc log.

## 1. GitHub Actions Secrets bắt buộc

Mở repository `BQI-Agent` → Settings → Secrets and variables → Actions → New repository secret. Gói duyệt biên tập không còn là secret cố định.

| Secret | Dùng để |
|---|---|
| `BQI_SOURCE_EVIDENCE_FEED_URL` (khuyến nghị) | URL HTTPS tới JSON feed được cập nhật hằng ngày trên raw.githubusercontent.com, gist.githubusercontent.com hoặc gitlab.com; feed được kiểm tra schema trước khi dùng. Không chấp nhận redirect hoặc host khác. |
| `BQI_SOURCE_EVIDENCE_JSON` (fallback) | Một JSON object hoặc mảng JSON gồm nhiều gói nguồn độc lập; mỗi gói có transcript, bản dịch tiếng Việt do người cung cấp, mô tả cảnh, URL và phương pháp xác minh. Dùng khi feed không cấu hình hoặc không khả dụng. |
| `BQI_TTS_SPEAKER_MAP_JSON` | Ánh xạ mỗi nhãn nhân vật sang preset VieNeu riêng |
| `YOUTUBE_CLIENT_ID` | OAuth YouTube |
| `YOUTUBE_CLIENT_SECRET` | OAuth YouTube |
| `YOUTUBE_REFRESH_TOKEN` | OAuth YouTube |

**Cổng duyệt tự động cho lịch hằng ngày:** không cần secret `BQI_EDITORIAL_APPROVAL_JSON`. Khi bỏ trống input `editorial_approval_json`, pipeline tự chạy `automated_quality_gate`: chỉ đạt nếu nguồn đã xác minh, có căn cứ quyền tải/sử dụng, đủ phân đoạn, bản dịch do người cung cấp/đã rà soát, kịch bản long + short đầy đủ và tiêu đề hợp lệ. Đây là kiểm tra tự động, không phải xác nhận của con người hoặc bảo đảm tuyệt đối về ngữ nghĩa. Nếu chủ kênh muốn duyệt thủ công, có thể nhập JSON hash-bound trong lần chạy thủ công; JSON sai vẫn bị chặn. Bản dịch máy chưa được rà soát sẽ không qua cổng.

**Nhập trực tiếp khi chạy thủ công (mới):** vào Actions → BQI Daily Video Production and YouTube Publishing → Run workflow. Có hai ô tùy chọn:
- `source_evidence_json`: dán nguyên JSON object chứa `long_video_source` và `short_video_source`; ô này ưu tiên hơn secret `BQI_SOURCE_EVIDENCE_JSON` trong lần chạy thủ công đó.
- `tts_speaker_map_json`: dán JSON object ánh xạ chính xác nhãn `speaker` sang tên voice VieNeu; ô này ưu tiên hơn secret `BQI_TTS_SPEAKER_MAP_JSON`.
Không dán dấu code fence, không bọc toàn bộ JSON trong dấu nháy, không nhập token/khóa OAuth vào các ô này. Hai ô chỉ áp dụng cho lần chạy thủ công, không lưu lại thành secret và không tự cập nhật lịch chạy hằng ngày. Preflight hiện báo vị trí dòng/cột khi JSON sai mà không in nội dung bí mật ra log. Nhãn AI hoặc nguồn gốc không rõ không tự động chặn tiếp nhận/biên tập; tuy nhiên nếu thiếu căn cứ quyền tải và tái sử dụng thì hệ thống không được đánh dấu `download_authorized: true` hoặc tự đăng công khai.

## 2. Source evidence

### Cloud media intake bằng GitHub Releases
Repository BQI-Agent hiện là repository công khai. Để runner cloud lấy được video lớn mà không commit MP4 vào Git:
1. Mở tab **Releases** của repository BQI-Agent và tạo một Release (không để ở trạng thái Draft).
2. Upload hai tệp video riêng biệt làm Release assets, ví dụ `long-source.mp4` và `short-source.mp4`. Chỉ upload tệp mà bạn có quyền tải, biên tập và tái sử dụng trên YouTube.
3. Tính SHA-256 của từng tệp trên máy của bạn; mỗi tệp phải dưới giới hạn 2 GB của pipeline.
4. Trong object `long_video_source` và `short_video_source` của source evidence, thêm:
```json
"github_release_asset": {
  "tag_name": "daily-sources-YYYYMMDD",
  "asset_name": "long-source.mp4",
  "sha256": "64-ky-tu-hex-SHA256-cua-tep"
}
```
Dùng cùng `tag_name` được tạo ở bước 1; asset name và SHA-256 phải đúng từng tệp. Mỗi object nguồn cũng phải có `source_video_id` là ID Douyin dạng số (8–30 chữ số); với link rút gọn `v.douyin.com`, nhập ID từ trang video gốc. Đối với Short, đổi thành `short-source.mp4` và SHA-256 của tệp Short. Hai asset phải khác nhau. Downloader tra đúng Release theo tag, tìm đúng tên asset, stream tệp và kiểm tra kích thước + SHA-256 trước khi cho pipeline dùng. Không cần GitHub token vì repository hiện công khai; không bật quyền ghi hoặc thêm secret chỉ để tải asset. Nếu Release/asset không tồn tại hoặc checksum sai, job dừng an toàn và không tự lấy nhầm tệp.


**Cách khuyến nghị để không phải thay secret mỗi ngày:** tạo một file JSON feed trên GitHub/GitLab do bạn kiểm soát, cập nhật gói nguồn đã được xác minh và cấp quyền mỗi ngày, rồi thêm URL raw của file đó thành secret `BQI_SOURCE_EVIDENCE_FEED_URL`. Workflow tải feed trước mỗi lần chạy, kiểm tra JSON và schema, sau đó mới đưa vào pipeline. Feed chỉ chấp nhận HTTPS từ `raw.githubusercontent.com`, `gist.githubusercontent.com` hoặc `gitlab.com`; redirect, host khác, cổng tùy chỉnh và file lớn hơn 2 MB bị từ chối. Nếu feed lỗi, workflow dùng `BQI_SOURCE_EVIDENCE_JSON` làm nguồn dự phòng. Feed tự cập nhật chỉ giúp tự động làm mới đầu vào; nó không tự xác minh quyền sử dụng, nội dung, bản dịch hoặc người nói. Mỗi gói vẫn phải có căn cứ thật.

Sao chép `input/source_evidence.example.json` thành `input/source_evidence.json` và điền gói nội dung. Có thể dùng một JSON object hoặc một JSON array gồm các object độc lập; validator kiểm tra từng gói. Gói trend cần metadata để ghép đúng trend; gói do chủ kênh cung cấp trực tiếp không bắt buộc có metadata trend và được ghi nhận riêng là owner-supplied source. Trước khi lưu vào GitHub Secrets, chạy `python scripts/validate_source_evidence.py input/source_evidence.json`; chỉ đưa lên khi hiện `VALID SOURCE EVIDENCE`. Khi tạo secret, dán nguyên JSON: một gói là object `{...}`; nhiều gói là array `[{...}, {...}]`. Mỗi gói phải có `matched_trend_title` hoặc `matched_trend_url` trùng với một trend được khám phá. Không thêm dấu nháy bao ngoài, không dán dấu ``` và không dán đường dẫn file. Pipeline chỉ gắn gói khớp tiêu đề/URL; không trộn các phân đoạn của các nguồn khác nhau. Bắt buộc:
- Với gói nguồn được phát hiện từ trend, có thể điền `matched_trend_title` hoặc `matched_trend_url` để ghép chính xác trend. Với cặp video do chủ kênh cung cấp trực tiếp, hai trường này được phép bỏ trống; pipeline sẽ gắn nhãn `owner_supplied_source` và không tuyên bố đó là trend đã phát hiện.
- `source_url` HTTPS, `platform`, `working_title_vi`.
- Chấp nhận `source_origin_status` may be `identified` or `unknown` (unknown original creator/origin is allowed, while a public Douyin URL is still required to retrieve the post); `footage_type` là `live_action`, `animation`, `ai_generated` hoặc `unknown`; `creator_ai_label` là `not_ai_generated`, `ai_generated` hoặc `unknown`. Video AI tạo sinh và nguồn không xác định vẫn được tiếp nhận để xử lý. Ghi đúng trạng thái biết được, không giả mạo xác minh. Vẫn phải xem trực tiếp footage (`human_visual_reviewed: true`).
- `content_verified: true` chỉ sau khi đã đối chiếu video gốc và transcript; ghi `verification_method`.
- `download_authorized: true` và `download_authorization_basis` ghi căn cứ sử dụng: ví dụ video của BQI, giấy phép cho phép chỉnh sửa/tái sử dụng, hoặc chấp thuận của chủ sở hữu.
- Ít nhất 6 phân đoạn, mỗi đoạn có `source_text`, `vietnamese_translation` do người cung cấp, `visual_description` đúng cảnh và `speaker`.
- Bản dịch máy được đánh dấu `machine_translated_pending_human_review` và chặn tự đăng cho đến khi được người kiểm tra.
- Phiếu rà soát nguồn chỉ là bản nháp; các trường bản dịch, mô tả cảnh, người nói và xác minh phải được hoàn thiện trước khi dùng làm source evidence cho sản xuất.

Không dùng RSS headline làm transcript. Không tự lấy hoặc tái sử dụng clip từ Douyin/Bilibili nếu không có quyền truy cập và sử dụng phù hợp.

## 3. Giọng đọc nhiều nhân vật

Thêm secret `BQI_TTS_SPEAKER_MAP_JSON`, ví dụ:
```json
{"Nhân vật A":"Mai Anh","Nhân vật B":"Hải Đăng","Người dẫn":"Thái Sơn"}
```
Tên voice phải trùng preset ID thực tế của VieNeu. Release gate chặn nếu còn nhân vật dùng giọng mặc định hoặc mapping rỗng.

## 4. OAuth YouTube

1. Tạo/chọn Google Cloud project do chủ kênh quản lý.
2. Enable YouTube Data API v3.
3. Tạo OAuth Client ID loại Desktop app, tải JSON.
4. Chạy local: `python -m scripts.generate_youtube_oauth --client-secrets client_secret.json`.
5. Thêm ba secrets `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN` như trên.

Workflow hằng ngày chỉ nghiên cứu và chuẩn bị bản nháp; không tự đăng công khai. Đăng công khai chỉ được thực hiện từ lần chạy thủ công khi chủ kênh bật `publish`, sổ upload lịch sử đã khôi phục hợp lệ và mọi cổng nguồn, giọng đọc, media, QC, release audit đều đạt. YouTube vẫn có thể từ chối upload do quota, quyền OAuth, giới hạn API hoặc chính sách kênh.

## 5. Video nguồn gốc

Mục tiêu của BQI là tải video nguồn thực tế từ nền tảng/nhà cung cấp có phương thức truy cập hợp lệ, sau đó cắt dựng chính video đó và lồng tiếng Việt. RSS headline, metadata, Pixabay/Pexels stock clip và thẻ minh họa không được coi là video nguồn. Không vượt DRM, anti-bot, paywall hoặc hạn chế nền tảng. Pipeline dùng yt-dlp để tải URL công khai được hỗ trợ, không dùng cookie/proxy hoặc né cơ chế chặn. Nếu yt-dlp không tải được và không có tệp `provided_media_path` hợp lệ, pipeline BLOCKED; không thay bằng stock hay hình minh họa. `provided_media_path` là fallback nhận tệp có sẵn, không phải dịch vụ tải tự động.

## 6. Lịch và kiểm tra

- Workflow chạy hằng ngày lúc 01:00 UTC (08:00 Việt Nam, 10:00 Nhật Bản) và có thể chạy thủ công trong Actions.
- Mục tiêu: 1 video dài ngang + 1 Short dọc mỗi ngày.
- Nếu thiếu video nguồn đã tải hợp lệ, source evidence khớp video, bản dịch do người cung cấp/đã rà soát, footage, speaker map, MP4/QC hoặc OAuth, hệ thống sẽ báo BLOCKED và không đăng.
- Xem MP4 và báo cáo tại Actions → run mới nhất → Artifacts.
- Upload dùng artifact `bqi-upload-ledger` để khôi phục sổ trạng thái từ workflow run trước và lưu lại sau mỗi lần chạy (retention 90 ngày). Khóa theo video nguồn + định dạng; ghi trạng thái `uploading` trước API call và cập nhật `uploaded` khi có video ID xác nhận. Nếu runner dừng hoặc API trả kết quả không rõ, ledger giữ `reconciliation_required` và chặn tự thử lại. Workflow cần quyền Actions read để tải artifact; đã khai báo trong `permissions`. Nếu artifact của lần chạy trước bị thiếu/hỏng, bước khôi phục thất bại và job dừng, không tự tạo ledger rỗng để đăng tiếp.
- Sổ upload chỉ được khôi phục từ lần chạy workflow cùng nhánh Git hiện tại; nhánh thử nghiệm không dùng chung trạng thái upload với `main`. Bước kiểm tra source evidence ghi output theo đúng định dạng GitHub Actions `GITHUB_OUTPUT`.


Không có cách hợp lệ để tự tạo thay chủ sở hữu OAuth token, API key hoặc bằng chứng nội dung nguồn.


## Chế độ chạy an toàn
- Nếu thiếu source evidence cơ bản hoặc speaker map đủ cho từng nhân vật, workflow vẫn chạy nghiên cứu trend hằng ngày, tạo plan và phiếu rà soát phụ đề công khai (nếu có), lưu artifact để tiếp tục xử lý; bỏ qua FFmpeg/TTS/tải nguồn/dựng video và tuyệt đối không đăng. Gói duyệt được nhập theo từng lần chạy thủ công sau khi đã kiểm tra artifact; lịch hằng ngày không thể tự tạo phê duyệt. Preflight chạy trước khi cài các dependency media nặng. Unit test chạy riêng ở CI khi có commit, không làm chậm lịch sản xuất hằng ngày.
- Nếu VieNeu-TTS hoặc speaker mapping lỗi, pipeline dừng sản xuất; không tự hạ chất lượng bằng eSpeak giọng mặc định. Mục tiêu giọng tự nhiên theo từng nhân vật không được thay bằng fallback chất lượng thấp.
- Push commit lên `main` chỉ chạy unit-test CI, không kích hoạt sản xuất video. Workflow sản xuất chỉ chạy theo lịch hằng ngày hoặc khi chạy thủ công; chạy thủ công mặc định không đăng, chỉ đăng khi bật input `publish`. Lịch hằng ngày chỉ đăng khi tất cả cổng kiểm tra đạt.
