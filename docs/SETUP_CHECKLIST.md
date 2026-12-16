# BQI-Agent – cấu hình để tự động tạo video dài, Short và đăng YouTube

Workflow sản xuất chỉ tải video trực tiếp từ URL Douyin công khai bằng yt-dlp. Chấp nhận `douyin.com` và các tên miền con thực sự kết thúc bằng `.douyin.com` (ví dụ `m.douyin.com`, `jingxuan.douyin.com`); từ chối tên miền giả mạo như `douyin.com.attacker.example`. Không nhận tệp video từ máy tính, GitHub Release, Commons, Bilibili, YouTube, stock hoặc nền tảng khác. Cả hai nguồn long/short phải là hai bài đăng Douyin riêng biệt; mỗi nguồn cần `download_authorized: true` và `download_authorization_basis` có căn cứ thật. Không dùng cookie/proxy, downloader private API hoặc vượt kiểm soát truy cập.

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
Có thể dán JSON thuần hoặc JSON nằm trong code fence Markdown (```json ... ```); hệ thống tự bóc lớp code fence và lớp JSON được quote phổ biến. Không nhập token/khóa OAuth vào các ô này. Hai ô chỉ áp dụng cho lần chạy thủ công, không lưu lại thành secret và không tự cập nhật lịch chạy hằng ngày. Nếu ô nhập thủ công có dữ liệu nhưng sai, lần chạy sẽ dừng an toàn thay vì tự đổi sang nguồn khác. Preflight báo vị trí dòng/cột khi JSON sai mà không in nội dung bí mật ra log. Nhãn AI hoặc nguồn gốc không rõ không tự động chặn tiếp nhận/biên tập; tuy nhiên nếu thiếu căn cứ quyền tải và tái sử dụng thì hệ thống không được đánh dấu `download_authorized: true` hoặc tự đăng công khai.

## 2. Source evidence

**Cách khuyến nghị để không phải thay secret mỗi ngày:** tạo một file JSON feed trên GitHub/GitLab do bạn kiểm soát, cập nhật gói nguồn đã được xác minh và cấp quyền mỗi ngày, rồi thêm URL raw của file đó thành secret `BQI_SOURCE_EVIDENCE_FEED_URL`. Workflow tải feed trước mỗi lần chạy, kiểm tra JSON và schema, sau đó mới đưa vào pipeline. Trong lịch tự động, feed mới hợp lệ được ưu tiên hơn secret cũ; nếu feed thiếu hoặc không hợp lệ, workflow thử `BQI_SOURCE_EVIDENCE_JSON` làm nguồn dự phòng. Trong lần chạy thủ công, JSON nhập trực tiếp là ưu tiên cao nhất và nếu đã nhập mà sai thì dừng an toàn. Feed chỉ chấp nhận HTTPS từ `raw.githubusercontent.com`, `gist.githubusercontent.com` hoặc `gitlab.com`; redirect, host khác, cổng tùy chỉnh và file lớn hơn 2 MB bị từ chối. Feed tự cập nhật chỉ giúp tự động làm mới đầu vào; nó không tự xác minh quyền sử dụng, nội dung, bản dịch hoặc người nói. Mỗi gói vẫn phải có căn cứ thật.

Sao chép `input/source_evidence.example.json` thành `input/source_evidence.json` và điền gói nội dung. Có thể dùng một JSON object hoặc một JSON array gồm các object độc lập; validator kiểm tra từng gói. Gói trend cần metadata để ghép đúng trend; gói do chủ kênh cung cấp trực tiếp không bắt buộc có metadata trend và được ghi nhận riêng là owner-supplied source. Trước khi lưu vào GitHub Secrets, chạy `python scripts/validate_source_evidence.py input/source_evidence.json`; chỉ đưa lên khi hiện `VALID SOURCE EVIDENCE`. Khi tạo secret, dán nguyên JSON: một gói là object `{...}`; nhiều gói là array `[{...}, {...}]`. Mỗi gói phải có `matched_trend_title` hoặc `matched_trend_url` trùng với một trend được khám phá. Không bọc toàn bộ JSON trong dấu nháy; code fence Markdown được parser hỗ trợ. Không dán đường dẫn file. Pipeline chỉ gắn gói khớp tiêu đề/URL; không trộn các phân đoạn của các nguồn khác nhau. Bắt buộc:
- Với gói nguồn được phát hiện từ trend, có thể điền `matched_trend_title` hoặc `matched_trend_url` để ghép chính xác trend. Với cặp video do chủ kênh cung cấp trực tiếp, hai trường này được phép bỏ trống; pipeline sẽ gắn nhãn `owner_supplied_source` và không tuyên bố đó là trend đã phát hiện.
- `source_url` HTTPS, `platform`, `working_title_vi`.
- Chấp nhận `source_origin_status` may be `identified` or `unknown` (unknown original creator/origin is allowed, while a public Douyin URL is still required to retrieve the post); `footage_type` là `live_action`, `animation`, `ai_generated` hoặc `unknown`; `creator_ai_label` là `not_ai_generated`, `ai_generated` hoặc `unknown`. Video AI tạo sinh và nguồn không xác định vẫn được tiếp nhận để xử lý. Ghi đúng trạng thái biết được, không giả mạo xác minh. Vẫn phải xem trực tiếp footage (`human_visual_reviewed: true`).
- `content_verified: true` chỉ sau khi đã đối chiếu video gốc và transcript; ghi `verification_method`.
- `download_authorized: true` và `download_authorization_basis` ghi căn cứ sử dụng: ví dụ video của BQI, giấy phép cho phép chỉnh sửa/tái sử dụng, hoặc chấp thuận của chủ sở hữu.
- Ít nhất 6 phân đoạn, mỗi đoạn có `source_text`, `vietnamese_translation` do người cung cấp, `visual_description` đúng cảnh và `speaker`.
- Bản dịch máy được đánh dấu `machine_translated_pending_human_review` và chặn tự đăng cho đến khi được người kiểm tra.
- Phiếu rà soát nguồn chỉ là bản nháp; các trường bản dịch, mô tả cảnh, người nói và xác minh phải được hoàn thiện trước khi dùng làm source evidence cho sản xuất.

Không dùng RSS headline làm transcript. Video sản xuất chỉ được tải từ bài đăng Douyin; không lấy video từ Bilibili hay nền tảng khác.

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

Mục tiêu của BQI là tải video nguồn thực tế trực tiếp từ bài đăng Douyin công khai, sau đó cắt dựng chính video đó và lồng tiếng Việt. RSS headline, metadata, Pixabay/Pexels stock clip và thẻ minh họa không được coi là video nguồn. Không vượt DRM, anti-bot, paywall hoặc hạn chế nền tảng. Pipeline dùng yt-dlp để tải URL Douyin công khai, không dùng cookie/proxy hoặc né cơ chế chặn. Nếu Douyin không cho tải bằng phương thức công khai, pipeline BLOCKED; không thay bằng nguồn khác, stock hay hình minh họa.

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


## 7. Chạy kiểm tra nguồn Douyin

Workflow `BQI Douyin Internal Review Intake` chỉ chạy thủ công từ GitHub Actions, không tự gọi các ID mẫu khi có commit code. Khi chạy, nhập hai URL Douyin công khai khác nhau và ID tương ứng. URL dạng `/video/ID` hoặc `?modal_id=ID` đều được đối chiếu ID trước khi tải. Nếu Douyin trả 403/cookie wall, workflow dừng nguồn đó, lưu manifest lỗi và không thử né hạn chế truy cập. CI và unit tests tiếp tục chạy độc lập khi commit.


## 8. Tự động thu nhận ứng viên để rà soát nội bộ

Workflow `BQI Douyin Candidate Internal Review` được kích hoạt khi file `research/douyin_review_targets.json` thay đổi trên nhánh `main`. Danh sách này chứa hai URL tìm kiếm công khai để bắt đầu kiểm tra. Workflow dùng `--review-only`: không yêu cầu xác nhận quyền tái sử dụng, không đánh dấu quyền đã có, không cho phép dùng trong sản xuất và không có bước đăng YouTube. Nếu tải được, artifact chứa MP4, ffprobe, contact sheet và bản ASR nháp; nếu bị Douyin chặn, artifact ghi lại lỗi. Đây là bước kiểm tra nội bộ, không phải quy trình phê duyệt quyền sử dụng.


Lịch workflow nội bộ: `BQI Douyin Candidate Internal Review` chạy hằng ngày lúc 08:30 Việt Nam. Mỗi lần chạy tự truy vấn Douyin công khai, chọn hai ID khác nhau chưa nằm trong seed hiện tại; nếu search provider không trả đủ hai kết quả thì dùng seed fallback và ghi lại lỗi. Các tệp tải được chỉ nằm trong artifact rà soát nội bộ 14 ngày; không được đưa vào pipeline sản xuất hoặc YouTube upload vì `production_use_approved=false`.


Chống lặp nguồn: chỉ sau khi manifest xác nhận tải thành công hai video khác nhau, workflow mới cập nhật seed bằng hai ID vừa rà soát. Nếu thiếu một video, bị 403 hoặc tải lỗi, seed cũ được giữ lại để lần chạy kế tiếp có thể thử lại. Push seed được tạo bằng GitHub Actions token và không kích hoạt lại workflow, tránh vòng lặp.
