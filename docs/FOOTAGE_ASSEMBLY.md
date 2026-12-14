# Dựng nhiều đoạn footage thật (manual edit plan)

BQI-Agent có bộ dựng thử nghiệm nhận danh sách đoạn cắt cụ thể do người biên tập chọn. Công cụ không tự chọn cảnh, không tạo cảnh AI, không lặp video nguồn và không tự đăng.

## 1. Tạo edit plan

Tạo JSON cạnh các tệp media, ví dụ `input/long-edit-plan.json`:

```json
{
  "version": 1,
  "video_format": "long",
  "voiceover": "long-voice.wav",
  "subtitles": "long.vi.srt",
  "source_origin": "unknown",
  "reuse_rights_status": "unknown",
  "human_review_status": "pending",
  "segments": [
    {
      "source": "source-a.mp4",
      "sha256": "THAY_BANG_SHA256_THUC_CUA_TEP",
      "in_seconds": 12.5,
      "out_seconds": 24.0
    },
    {
      "source": "source-b.mp4",
      "sha256": "THAY_BANG_SHA256_THUC_CUA_TEP",
      "in_seconds": 41.0,
      "out_seconds": 55.0
    }
  ]
}
```

Đường dẫn media được tính tương đối từ thư mục chứa edit plan. Mỗi SHA-256 phải là giá trị thực của tệp; placeholder ở trên không hợp lệ. Các mốc cắt phải nằm trong thời lượng nguồn. Thời lượng tổng footage phải khớp voiceover trong sai số mặc định 1,5 giây. Phụ đề phải có timestamp và không vượt timeline video.

## 2. Chạy dựng preview

```bash
python scripts/render_footage_assembly.py input/long-edit-plan.json
```

Tùy chọn đường dẫn đầu ra:

```bash
python scripts/render_footage_assembly.py input/long-edit-plan.json --output output/long-preview.mp4
```

Kết quả là MP4 preview cùng file `.render-report.json`. Báo cáo luôn ghi `publishable: false`; trạng thái quyền sử dụng không được tự suy đoán hoặc nâng cấp.

## 3. Tách nguồn video dài và Shorts

Tạo một edit plan riêng cho `long` và một edit plan riêng cho `short`, với các video nguồn khác nhau. Kiểm tra trước khi bàn giao:

```bash
python scripts/verify_distinct_footage_plans.py input/long-edit-plan.json input/short-edit-plan.json
```

Lệnh sẽ từ chối nếu hai plan có bất kỳ SHA-256 nguồn nào trùng nhau.

## Lưu ý vận hành

- Đây là bộ dựng theo edit decision list, chưa tự động chọn cảnh hoặc tự xác định người nói.
- Bảng visual review và cue sheet là tài liệu để người biên tập chọn đoạn, đối chiếu lời thoại và map giọng.
- Không dùng footage bị giữ lại do không phù hợp chủ đề; nguồn có nội dung tôn giáo vẫn bị loại theo bộ lọc biên tập hiện hành.
- Dựng preview nội bộ không đồng nghĩa có quyền đăng công khai. Tính năng xuất bản vẫn bị khóa nếu chưa được chủ kênh duyệt.

## 4. Chuyển bảng chọn cảnh đã duyệt thành edit plan

Source-intake hiện tạo thêm CSV chọn cảnh từ mỗi visual-review board bằng `scripts/build_footage_selection_templates.py`; mọi dòng mặc định `include=false`, `review_status=pending`, speaker/voice để trống. Có adapter `scripts/build_footage_edit_plan.py` để chuyển lựa chọn thủ công đã duyệt thành edit plan, tự ghim SHA-256 của video nguồn và từ chối đoạn chưa duyệt hoặc chưa gán speaker/voice. Tạo CSV theo mẫu `docs/FOOTAGE_SELECTION_TEMPLATE.csv` với các cột:

- `include`: `true` nếu chọn đoạn, `false` nếu bỏ qua.
- `in_seconds`, `out_seconds`: mốc cắt trên video nguồn.
- `speaker_id`, `voice_id`: map đã được người biên tập xác nhận; không để trống.
- `visual_match_note`: ghi chú vì sao cảnh khớp lời thuyết minh.
- `review_status`: phải là `approved` đối với mọi dòng được chọn.

Ví dụ chạy trong thư mục workspace chứa video, voiceover, SRT và CSV:

```bash
python scripts/build_footage_edit_plan.py \\
  --workspace input/production-long \\
  --selections selection.csv \\
  --source source.mp4 \\
  --voiceover voiceover.vi.wav \\
  --subtitles subtitles.vi.srt \\
  --format long
python scripts/render_footage_assembly.py input/production-long/long-edit-plan.json
```

Làm tương tự trong một workspace khác cho `short`, với một video nguồn khác. Sau đó chạy `verify_distinct_footage_plans.py` cho hai plan. Adapter không tải video, không tự chọn cảnh, không tạo voiceover và không xác nhận quyền tái sử dụng; các trường nguồn/quyền vẫn giữ `unknown` nếu chưa có bằng chứng. Chỉ các đoạn có lựa chọn và phê duyệt rõ ràng mới được đưa vào plan.

## 5. Thay thế nguồn cũ bằng hai video mới

Workflow **BQI Authorized Source Intake** hiện không còn cố định vào hai video cũ. Khi có hai video Douyin phù hợp và có căn cứ tải/biên tập, đưa hai tệp MP4 vào GitHub Release của repository, sau đó chạy workflow thủ công với:

- `release_tag`: tag Release chứa hai tệp.
- `long_asset_name` và `short_asset_name`: đúng tên hai tệp MP4 khác nhau.
- `long_asset_sha256` và `short_asset_sha256`: SHA-256 thực tế của từng tệp.

Workflow kiểm tra tên tệp, định dạng MP4, SHA-256, dung lượng tối đa 2 GiB mỗi tệp và từ chối hai tệp trùng hash trước khi phân tích. Sau đó nó tạo FFprobe, contact sheet, ASR tiếng Trung, bản dịch máy nháp, cue sheet và bảng chọn cảnh. Bản dịch máy và bảng hình–lời vẫn cần rà soát; workflow không xác nhận quyền tác giả/tái sử dụng và không xuất bản video.


## 6. Chạy và đăng từng định dạng ở các lượt riêng

Workflow `BQI Daily Video Production and YouTube Publishing` có input `publish_format`: `none`, `long` hoặc `short`. Mỗi lượt chỉ được phép chọn một định dạng; mặc định là `none` và `publish=false`, vì vậy chạy workflow không tự đăng công khai.

Quy trình vận hành:
1. Chạy workflow với `publish=false` và `publish_format=none` để nghiên cứu/chuẩn bị, không đăng.
2. Khi video dài đã có MP4, QC, source evidence, giọng đọc theo nhân vật và duyệt nội dung hợp lệ, chạy lượt riêng với `publish=true`, `publish_format=long`.
3. Chạy lượt khác cho Short với `publish=true`, `publish_format=short` khi Short đã sẵn sàng. Không cần chờ hai video cùng sẵn sàng.
4. Upload ledger được khôi phục giữa các lượt; nếu ledger không khôi phục được thì upload công khai bị khóa để tránh đăng trùng.

Kiểm tra MP4 và release audit chỉ áp dụng cho định dạng được chọn. Lượt `none` kiểm tra cả hai định dạng nhưng không đăng. Hai định dạng vẫn phải dùng nguồn video khác nhau theo source evidence và kiểm tra SHA-256 hiện hành.

Không dùng lịch cron để tự đăng: lịch hằng ngày chỉ chạy nghiên cứu/chuẩn bị. Việc đăng công khai vẫn cần một lần workflow_dispatch có `publish=true` và chọn đúng một định dạng. Nếu một lượt lỗi, chạy lại riêng định dạng đó; không cần chạy lại định dạng còn lại.
