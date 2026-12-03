from __future__ import annotations

from typing import Any


class SourceAdaptationError(ValueError):
    pass


def build_source_led_scripts(evidence: dict[str, Any]) -> dict[str, Any]:
    """Build review-only scripts from supplied bilingual source segments.

    This module does not scrape platforms, translate automatically, or infer missing
    dialogue. Every Vietnamese line must be supplied with its matching source text.
    """
    if not isinstance(evidence, dict) or evidence.get("content_verified") is not True:
        raise SourceAdaptationError("Source content is not verified.")
    source_url = str(evidence.get("source_url", "")).strip()
    platform = str(evidence.get("platform", "")).strip()
    method = str(evidence.get("verification_method", "")).strip()
    rights = str(evidence.get("rights_status", "")).strip()
    if not source_url.startswith("https://") or not platform or not method:
        raise SourceAdaptationError("Missing HTTPS source URL, platform, or verification method.")
    if rights not in {"owned", "licensed", "public_domain"}:
        raise SourceAdaptationError("Source usage rights are not documented as owned/licensed/public domain.")
    segments = evidence.get("segments")
    if not isinstance(segments, list) or len(segments) < 6:
        raise SourceAdaptationError("At least six bilingual source segments are required.")
    normalized = []
    for index, item in enumerate(segments, start=1):
        if not isinstance(item, dict):
            raise SourceAdaptationError(f"Segment {index} must be an object.")
        source_text = str(item.get("source_text", "")).strip()
        vietnamese = str(item.get("vietnamese_translation", "")).strip()
        visual = str(item.get("visual_description", "")).strip()
        if not source_text or not vietnamese or not visual:
            raise SourceAdaptationError(
                f"Segment {index} requires source_text, vietnamese_translation, and visual_description."
            )
        normalized.append({
            "source_text": source_text,
            "translation": vietnamese,
            "visual": visual,
            "speaker": str(item.get("speaker", "")).strip() or "Người dẫn",
        })

    title = str(evidence.get("working_title_vi", "")).strip()
    if not 10 <= len(title) <= 90:
        raise SourceAdaptationError("A Vietnamese working_title_vi between 10 and 90 characters is required.")

    long_sections = []
    for index, segment in enumerate(normalized):
        if index == 0:
            name = "Hook"
        elif index == len(normalized) - 1:
            name = "CTA"
        elif index == len(normalized) - 2:
            name = "Payoff"
        else:
            name = f"Diễn biến {index}"
        long_sections.append({
            "time": f"Phân đoạn {index + 1}",
            "name": name,
            "narration": segment["translation"],
            "visual": segment["visual"],
            "source_text": segment["source_text"],
            "speaker": segment["speaker"],
        })

    short_segments = normalized[:min(5, len(normalized))]
    short_beats = []
    for index, segment in enumerate(short_segments):
        name = ("Hook", "Diễn biến", "Tăng tiến", "Punchline", "CTA")[min(index, 4)]
        short_beats.append({
            "time": f"Nhịp {index + 1}",
            "name": name,
            "dialogue": segment["translation"],
            "visual": segment["visual"],
            "source_text": segment["source_text"],
            "speaker": segment["speaker"],
        })

    source_metadata = {
        "source_url": source_url,
        "platform": platform,
        "verification_method": method,
        "rights_status": rights,
        "adaptation_method": "human_supplied_bilingual_segments",
        "requires_human_semantic_review": True,
    }
    return {
        "source_evidence": evidence,
        "long_video": {
            "format": "long",
            "working_title": title,
            "target_duration": "Chưa ước lượng; cần biên tập nhịp và thời lượng",
            "status": "draft_needs_human_translation_and_editorial_review",
            "sections": long_sections,
            "production_notes": [
                "Lời thoại tiếng Việt lấy từ bản dịch được cung cấp cho từng đoạn nguồn.",
                "Không tự thêm tình tiết, phát ngôn hoặc kết luận ngoài nguồn.",
                "Cần người biên tập đối chiếu ngữ nghĩa, sắc thái, tên riêng và ngữ cảnh.",
            ],
        },
        "short_video": {
            "format": "short",
            "working_title": title,
            "target_duration": "Chưa ước lượng; cần biên tập nhịp và thời lượng",
            "status": "draft_needs_human_translation_and_editorial_review",
            "beats": short_beats,
            "production_notes": [
                "Bản rút gọn chỉ sử dụng các phân đoạn dịch đã cung cấp.",
                "Cần người biên tập xác nhận không làm sai lệch ý nghĩa nguồn.",
            ],
        },
        "source_metadata": source_metadata,
        "approval": {
            "passed": False,
            "approval_method": "human_review_required",
            "notice": "Có dữ liệu song ngữ không đồng nghĩa bản dịch đã chính xác hoặc được duyệt phát hành.",
        },
    }
