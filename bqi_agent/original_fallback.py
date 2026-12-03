from __future__ import annotations

from typing import Any
import re


def build_original_trend_scripts(item: dict[str, Any]) -> dict[str, Any]:
    """Create clearly labeled original commentary from discovery metadata only.

    This does not translate or reconstruct the source video and makes no claims
    beyond the fact that a headline/link was discovered by the research feed.
    """
    evergreen = item.get("discovery_type") == "original_evergreen_fallback"
    original_title = " ".join(str(item.get("title") or "Chủ đề đang được quan tâm").split())[:180]
    title = original_title
    if re.search(r"[\u3400-\u9fff]", original_title):
        # Do not render untranslated Chinese glyphs with a Latin-only font or imply a verified translation.
        title = "Một tiêu đề tiếng Trung vừa được BQI thu thập"
    source = " ".join(str(item.get("source") or "nguồn tin công khai").split())[:100]
    url = str(item.get("url") or "")
    if evergreen:
        title = "Cách kiểm tra xu hướng video trước khi tin và chia sẻ"
        source = "BQI biên tập gốc"
        url = "https://www.youtube.com/@BQI.P11"
    if not url.startswith("https://"):
        raise ValueError("Fallback trend item must include an HTTPS source URL.")

    long_lines = [
        ("Mở đầu", ("Hôm nay BQI chia sẻ cách kiểm tra một xu hướng video trước khi tin hoặc chia sẻ. Nội dung là hướng dẫn biên tập gốc, không dựa trên một sự kiện đang diễn ra." if evergreen else f"Hôm nay, hệ thống BQI ghi nhận một tiêu đề đáng chú ý trong luồng thông tin: {title}. Đây là bản tin phân tích độc lập dựa trên dữ liệu tiêu đề và đường dẫn công khai, không phải bản dịch video gốc.")),
        ("Điều đã biết", ("Đây là hướng dẫn do BQI tự biên soạn, không phải tường thuật một sự kiện hoặc xu hướng đang diễn ra." if evergreen else f"Nguồn được ghi nhận là {source}. Dữ liệu hiện có chỉ xác nhận tiêu đề và liên kết đã được thu thập; chúng ta chưa xác minh toàn bộ nội dung bài viết hay video liên quan.")),
        ("Đọc tiêu đề thận trọng", "Một tiêu đề có thể gợi sự tò mò, nhưng không đủ để kết luận toàn bộ sự việc. Vì vậy, video này tách bạch điều hệ thống quan sát được với những điều chưa có bằng chứng."),
        ("Điều cần kiểm tra", "Khi đọc thêm nguồn, cần đối chiếu thời điểm đăng, bối cảnh, nhân vật được nhắc tới và các chi tiết quan trọng với ít nhất một nguồn độc lập."),
        ("Góc nhìn", "Điểm đáng chú ý hôm nay không phải là suy đoán phần còn thiếu, mà là cách một chủ đề được đặt tiêu đề và thu hút sự chú ý. Hãy giữ tư duy phản biện trước khi chia sẻ."),
        ("Kết", ("Hãy áp dụng các bước kiểm tra này trước khi chia sẻ nội dung trên mạng xã hội. Theo dõi BQI để xem các hướng dẫn và phân tích tiếp theo." if evergreen else f"Bạn có thể mở nguồn tham khảo trong phần mô tả để tự kiểm tra: {url}. BQI sẽ tiếp tục cập nhật khi có dữ liệu đáng tin cậy hơn. Đây là bản tổng hợp metadata, không phải xác minh nội dung nguồn.")),
    ]
    long_sections = []
    for index, (name, narration) in enumerate(long_lines):
        start, end = index * 15, (index + 1) * 15
        long_sections.append({
            "time": f"{start // 60:02d}:{start % 60:02d}–{end // 60:02d}:{end % 60:02d}",
            "name": name,
            "narration": narration,
            "visual": "Thẻ đồ họa biên tập gốc với tiêu đề, nguồn tham khảo và nhãn chưa xác minh",
            "speaker": "Người dẫn",
        })

    short_lines = [
        ("Hook", ("Trước khi chia sẻ một video đang viral, bạn đã kiểm tra nguồn chưa?" if evergreen else f"Một tiêu đề mới vừa được BQI ghi nhận: {title}.")),
        ("Dữ liệu", ("Đây là hướng dẫn gốc của BQI, không phải tin tức về một sự kiện cụ thể." if evergreen else f"Nguồn hiển thị: {source}. Hiện chúng ta mới xác nhận metadata, chưa xác minh toàn bộ nội dung.")),
        ("Góc nhìn", "Đừng biến tiêu đề thành kết luận. Hãy kiểm tra bối cảnh và đối chiếu nguồn độc lập."),
        ("Lưu ý", "Video này là phân tích độc lập từ metadata công khai, không phải bản dịch hay trích lại video gốc."),
        ("CTA", ("Kiểm tra nguồn trước khi chia sẻ. Theo dõi BQI để xem nội dung tiếp theo." if evergreen else "Mở liên kết nguồn trong mô tả và theo dõi BQI để cập nhật khi có thông tin đã kiểm chứng.")),
    ]
    short_beats = []
    for index, (name, dialogue) in enumerate(short_lines):
        start, end = index * 8, (index + 1) * 8
        short_beats.append({
            "time": f"{start // 60:02d}:{start % 60:02d}–{end // 60:02d}:{end % 60:02d}",
            "name": name,
            "dialogue": dialogue,
            "visual": "Thẻ đồ họa biên tập gốc, hiển thị rõ trạng thái metadata chưa xác minh",
            "speaker": "Người dẫn",
        })

    approval = {
        "passed": True,
        "approval_method": "original_metadata_commentary_gate",
        "reviewer": "BQI-Agent deterministic fallback policy",
        "approved_at": str(item.get("collected_at") or "generated-at-runtime"),
        "checks": {
            "clearly_labeled_original_commentary": True,
            "no_source_video_translation_claim": True,
            "no_unverified_event_claims": True,
            "source_url_is_https": True,
            "unverified_status_disclosed": True,
        },
        "notice": "Chỉ cho phép dựng bản tổng hợp metadata; không cho phép coi là bản tin đã xác minh hoặc tự động đăng công khai.",
    }
    return {
        "production_mode": "original_evergreen_commentary" if evergreen else "original_metadata_commentary",
        "source_metadata": {
            "source_url": url,
            "source": source,
            "original_title": original_title,
            "display_title_note": "Chinese source headline is not translated or presented as verified.",
            "content_status": "metadata_only_not_content_verified",
            "rights_status": "source_media_not_downloaded_or_reused",
        },
        "long_video": {
            "format": "long",
            "working_title": f"BQI điểm tin: {title[:65]}",
            "status": "original_commentary_preview_only",
            "sections": long_sections,
            "approval": dict(approval),
        },
        "short_video": {
            "format": "short",
            "working_title": f"Điểm tin nhanh: {title[:65]}",
            "status": "original_commentary_preview_only",
            "beats": short_beats,
            "approval": dict(approval),
        },
    }
