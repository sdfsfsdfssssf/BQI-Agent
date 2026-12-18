from __future__ import annotations

from typing import Any


class SourceAdaptationError(ValueError):
    pass


def build_source_led_scripts(evidence: dict[str, Any]) -> dict[str, Any]:
    """Build source-led scripts only from verified source segments and supplied translations."""
    if not isinstance(evidence, dict):
        raise SourceAdaptationError("Source evidence package must be an object.")
    source_url = str(evidence.get("source_url", "")).strip()
    platform = str(evidence.get("platform", "")).strip()
    verification_method = str(evidence.get("verification_method", "")).strip()
    if not source_url.startswith("https://") or not platform:
        raise SourceAdaptationError("Missing HTTPS source URL or platform.")
    if evidence.get("content_verified") is not True or not verification_method:
        raise SourceAdaptationError("Source content must be verified and verification_method documented.")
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
        cue = {
            "source_text": source_text,
            "translation": vietnamese,
            "visual": visual,
            "speaker": str(item.get("speaker", "")).strip() or "Người dẫn",
        }
        has_start = item.get("start_seconds") is not None or item.get("start") is not None
        has_end = item.get("end_seconds") is not None or item.get("end") is not None
        if has_start != has_end:
            raise SourceAdaptationError(f"Segment {index} must provide both start and end timestamps.")
        if has_start:
            try:
                cue_start = float(item.get("start_seconds", item.get("start")))
                cue_end = float(item.get("end_seconds", item.get("end")))
            except (TypeError, ValueError) as exc:
                raise SourceAdaptationError(f"Segment {index} has invalid source timestamps.") from exc
            if cue_start < 0 or cue_end <= cue_start:
                raise SourceAdaptationError(f"Segment {index} has invalid source timestamp range.")
            cue["start_seconds"] = cue_start
            cue["end_seconds"] = cue_end
        normalized.append(cue)

    title = str(evidence.get("working_title_vi", "")).strip()
    if not 10 <= len(title) <= 90:
        raise SourceAdaptationError("A Vietnamese working_title_vi between 10 and 90 characters is required.")

    def time_range(start_seconds: int, duration_seconds: int) -> str:
        end_seconds = start_seconds + duration_seconds
        return (f"{start_seconds // 60:02d}:{start_seconds % 60:02d}"
                f"–{end_seconds // 60:02d}:{end_seconds % 60:02d}")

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
            "time": time_range(index * 30, 30),
            "name": name,
            "narration": segment["translation"],
            "visual": segment["visual"],
            "source_text": segment["source_text"],
            "speaker": segment["speaker"],
            **({"start_seconds": segment["start_seconds"], "end_seconds": segment["end_seconds"]}
               if "start_seconds" in segment else {}),
        })

    short_segments = normalized[:min(5, len(normalized))]
    short_beats = []
    for index, segment in enumerate(short_segments):
        name = ("Hook", "Diễn biến", "Tăng tiến", "Punchline", "CTA")[min(index, 4)]
        short_beats.append({
            "time": time_range(index * 6, 6),
            "name": name,
            "dialogue": segment["translation"],
            "visual": segment["visual"],
            "source_text": segment["source_text"],
            "speaker": segment["speaker"],
            **({"start_seconds": segment["start_seconds"], "end_seconds": segment["end_seconds"]}
               if "start_seconds" in segment else {}),
        })

    translation_meta = evidence.get("translation_metadata") or {
        "status": "human_supplied",
        "engine": "human",
    }
    machine_translated = translation_meta.get("status") == "machine_translated_pending_human_review"
    source_metadata = {
        "source_url": source_url,
        "platform": platform,
        "source_content_status": "verified",
        "verification_method": verification_method,
        "copyright_confirmation": "disabled_by_owner_configuration",
        "adaptation_method": "local_machine_translation_then_human_review" if machine_translated else "human_supplied_bilingual_segments",
        "translation_metadata": translation_meta,
        "requires_human_semantic_review": machine_translated,
    }
    return {
        "source_evidence": evidence,
        "long_video": {
            "format": "long",
            "working_title": title,
            "target_duration": "Ước lượng bản nháp 30 giây/đoạn; căn thời gian theo giọng đọc",
            "status": "draft_needs_human_translation_and_editorial_review" if machine_translated else "draft_ready_for_automated_quality_gate",
            "sections": long_sections,
            "production_notes": [
                "Lời thoại tiếng Việt được ghép theo từng đoạn transcript nguồn; không tự thêm tình tiết hoặc phát ngôn.",
                "Bản dịch máy chỉ là bản nháp, cần người biên tập đối chiếu ngữ nghĩa, sắc thái, tên riêng và ngữ cảnh.",
                "Không được coi việc dịch tự động là xác minh nội dung nguồn hoặc duyệt phát hành.",
            ],
        },
        "short_video": {
            "format": "short",
            "working_title": title,
            "target_duration": "Ước lượng bản nháp 6 giây/nhịp; căn thời gian theo giọng đọc",
            "status": "draft_needs_human_translation_and_editorial_review" if machine_translated else "draft_ready_for_automated_quality_gate",
            "beats": short_beats,
            "production_notes": [
                "Bản rút gọn chỉ sử dụng các phân đoạn dịch đã cung cấp.",
                "Bản dịch máy chưa được duyệt sẽ không được tự động phát hành.",
            ],
        },
        "source_metadata": source_metadata,
        "approval": {
            "passed": False,
            "approval_method": "human_review_required",
            "notice": "Nội dung nguồn đã qua bước xác minh; cổng tự động chỉ nhận bản dịch do người cung cấp, không nhận bản dịch máy chưa duyệt.",
        },
    }
