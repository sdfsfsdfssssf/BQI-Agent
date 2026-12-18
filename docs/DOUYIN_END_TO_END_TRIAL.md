# BQI.P11 — chạy thử đầu-cuối với nguồn Douyin

Tài liệu này mô tả quy trình thử nghiệm thật trên máy của người vận hành. Control Tower và CI không tự cung cấp video Douyin, quyền sử dụng, tài khoản OAuth hay kết quả upload.

## 0. Điều kiện

- Python 3.12 (CI dùng 3.12; máy cá nhân có thể dùng 3.12 để giảm khác biệt môi trường).
- FFmpeg/ffprobe có trong PATH.
- Cài dependency theo README: `python -m pip install -r requirements.txt`, `requirements-translation.txt`, `requirements-production.txt`.
- Chỉ dùng hai bài đăng Douyin công khai khác nhau mà bạn có căn cứ hợp lệ để tải, chỉnh sửa và tái sử dụng. Ghi căn cứ riêng cho từng nguồn. Nếu chỉ có quyền xem/nghiên cứu nội bộ, không dùng gói đó để sản xuất hoặc đăng.
- Không dùng cookie, proxy, website tải hộ, private API hoặc cách vượt HTTP 403/login/DRM. Nếu Douyin từ chối truy cập, dừng tại bước tải.

## 1. Tải hai nguồn Douyin riêng biệt

Thay URL, ID và căn cứ bên dưới bằng thông tin thật. ID phải khớp bài đăng Douyin.

```bash
python scripts/douyin_source_intake.py \
  --long-url "https://www.douyin.com/video/LONG_VIDEO_ID" \
  --long-id "LONG_VIDEO_ID" \
  --long-rights-basis "Ghi căn cứ thật cho quyền tải, biên tập và tái sử dụng video dài" \
  --short-url "https://www.douyin.com/video/SHORT_VIDEO_ID" \
  --short-id "SHORT_VIDEO_ID" \
  --short-rights-basis "Ghi căn cứ thật cho quyền tải, biên tập và tái sử dụng Short" \
  --rights-confirmed \
  --output-dir source-intake
```

Không dùng chuỗi LONG_VIDEO_ID/SHORT_VIDEO_ID theo nghĩa đen. Lệnh chỉ thành công khi có hai MP4 khác nhau; manifest lưu ID, dung lượng và SHA-256. `--rights-confirmed` là xác nhận do người vận hành khai báo, không phải xác minh pháp lý độc lập. Không bật cờ này nếu không có căn cứ thật.

Nếu chỉ có căn cứ xem nội bộ và muốn tạo phiếu rà soát riêng tư, bỏ `--rights-confirmed`, thêm `--review-only`. Chế độ này không tạo nguồn được duyệt sản xuất và không thể dùng để đăng YouTube.

## 2. Tạo transcript tiếng Trung và bản dịch nháp

```bash
python scripts/transcribe_source_intake.py source-intake base
python scripts/translate_asr_drafts.py source-intake/transcripts source-intake/translations
python scripts/prepare_dubbing_cues.py source-intake/translations source-intake/dubbing-cues
python scripts/build_source_evidence_review.py source-intake --output source-intake/source-evidence-review.json
```

ASR và bản dịch máy chỉ là bản nháp. Nếu muốn diarization tùy chọn, cần cài `requirements-diarization.txt`, chấp nhận điều khoản truy cập model pyannote và cấu hình `HF_TOKEN`; sau đó chạy lại lệnh ASR với `--diarize`. Nhãn speaker chỉ là cụm giọng vô danh, không nhận diện danh tính nhân vật trên hình.

## 3. Hoàn tất phiếu duyệt bằng kiểm tra thực tế

Mở `source-intake/source-evidence-review.json` và chỉ sửa sau khi đã xem video, nghe lại âm thanh và đối chiếu transcript. Với cả `long_video_source` và `short_video_source`:

- Đặt `human_visual_reviewed: true` chỉ sau khi đã xem toàn bộ footage.
- Đặt `content_verified: true` và ghi `verification_method` sau khi đối chiếu nội dung thực tế.
- Ghi `footage_type` và `creator_ai_label` theo điều quan sát/xác minh được; nếu chưa rõ, giữ `unknown`.
- Điền `visual_description` cho từng phân đoạn, đúng với hình đang xuất hiện.
- Kiểm tra từng `vietnamese_translation`; sửa bản dịch sai và chỉ đổi `translation_metadata.status` thành `human_reviewed` sau khi con người đã rà soát.
- Kiểm tra `speaker` và `speaker_assignment`; nhãn diarization chưa được đối chiếu hình phải giữ trạng thái chờ xác minh. Không tự gán tên nhân vật chỉ từ giọng nói.
- Giữ nguyên `source_video_id`, `source_sha256`, `source_size_bytes`, `source_url` do intake tạo; không tự thay hash.

Không biến một lời khai quyền sử dụng thành giấy phép đã được xác minh. Cần có căn cứ thật, ví dụ nội dung do chính bạn sở hữu hoặc sự cho phép phù hợp của chủ quyền. Nếu chưa có, dừng ở chế độ rà soát nội bộ.

## 4. Kiểm tra gói nguồn trước khi chạy pipeline

```bash
python scripts/validate_source_evidence.py source-intake/source-evidence-review.json
```

Nếu validator báo lỗi, sửa đúng các trường còn thiếu sau khi xác minh; không xóa hoặc làm yếu cổng kiểm tra để ép chạy. Khi hợp lệ, sao chép JSON vào `input/source_evidence.json` (tạo thư mục `input` nếu chưa có).

Tạo `input/speaker_voice_map.json` ánh xạ từng nhãn speaker đã xác minh sang preset voice VieNeu thực sự có sẵn. Ví dụ cấu trúc (thay tên và preset bằng các giá trị tồn tại trong môi trường của bạn):

```json
{
  "SPEAKER_00": "TEN_PRESET_VIENEU_THAT",
  "SPEAKER_01": "TEN_PRESET_VIENEU_KHAC"
}
```

Không để nguyên ví dụ placeholder. Một voice đơn không phải lồng tiếng phân vai; nếu chỉ dùng một giọng thuyết minh, cần mô tả đúng là một giọng và không tuyên bố voice theo nhân vật.

## 5. Chạy pipeline và dashboard

```bash
SOURCE_EVIDENCE_VALID=true python scripts/validate_production_inputs.py
python -m bqi_agent.cli run
python scripts/run_control_tower.py
```

Mở `http://127.0.0.1:8765` trên cùng máy. Giữ terminal chạy. Dashboard chỉ bind localhost, không phải dịch vụ cloud. Pipeline chỉ được coi là sẵn sàng cho người duyệt phát hành khi có hai MP4 mới (long + Short) độc lập, manifest/voice/subtitle/script khớp hash và báo cáo QC đạt.

## 6. Điều kiện trước khi đăng YouTube

- Xem và nghe toàn bộ hai MP4; technical QC không thay thế duyệt nội dung.
- Cấu hình OAuth và upload ledger theo `docs/SETUP_CHECKLIST.md`.
- Không bật publish nếu quyền sử dụng, voice mapping, bản dịch, QC, ledger hoặc OAuth chưa được kiểm tra.
- Workflow mặc định không đăng công khai. Upload chỉ chạy khi chủ kênh chủ động khởi chạy workflow thủ công, chọn định dạng và bật publish; quota/API/chính sách YouTube vẫn có thể từ chối.

## Báo cáo thử nghiệm tối thiểu

Một lần thử đầu-cuối chỉ được ghi là thành công khi lưu được: hai URL/ID Douyin, hai MP4 có SHA-256, phiếu nguồn đã duyệt, transcript và bản dịch đã rà soát, voice map, hai MP4 đầu ra riêng biệt, hai QC JSON khớp file, và (nếu đã đăng) URL/video ID YouTube do API trả về. CI thành công với fixture tổng hợp không thay thế bằng chứng này.
