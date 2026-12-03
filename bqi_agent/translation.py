from __future__ import annotations

from copy import deepcopy
from typing import Any


class TranslationError(ValueError):
    """A required local translation could not be completed safely."""


def translate_source_evidence(evidence: dict[str, Any]) -> dict[str, Any]:
    """Fill missing Chinese-to-Vietnamese translations with local Argos Translate.

    Supplied human translations are preserved. Machine output is explicitly marked
    as unreviewed and never changes source verification or editorial approval flags.
    """
    if not isinstance(evidence, dict):
        raise TranslationError("Source evidence must be a JSON object.")
    result = deepcopy(evidence)
    segments = result.get("segments")
    if not isinstance(segments, list):
        return result
    missing = [
        index for index, segment in enumerate(segments)
        if isinstance(segment, dict) and not str(segment.get("vietnamese_translation", "")).strip()
    ]
    if not missing:
        result.setdefault("translation_metadata", {
            "status": "human_supplied",
            "engine": "human",
            "translated_segments": 0,
            "human_supplied_segments": len(segments),
        })
        return result
    if str(result.get("source_language", "zh-CN")).lower() not in {"zh", "zh-cn", "zh-hans", "chinese", "zh_cn"}:
        raise TranslationError("Automatic translation currently supports Chinese (zh-CN) source segments only.")
    for index in missing:
        segment = segments[index]
        if not isinstance(segment, dict) or not str(segment.get("source_text", "")).strip():
            raise TranslationError(f"Segment {index + 1} is missing Chinese source_text.")
        if not str(segment.get("visual_description", "")).strip():
            raise TranslationError(f"Segment {index + 1} is missing visual_description.")
    try:
        from argostranslate import translate
        translator = translate.get_translation_from_codes("zh", "vi")
    except Exception as exc:
        raise TranslationError(
            "Không khởi tạo được mô hình Argos zh→vi (trực tiếp hoặc qua ngôn ngữ trung gian). "
            "Hãy cài requirements-translation.txt và chạy scripts/install_translation_model.py."
        ) from exc
    if translator is None:
        raise TranslationError(
            "Không tìm thấy mô hình Argos zh→vi đã cài (trực tiếp hoặc qua ngôn ngữ trung gian). "
            "Hãy chạy scripts/install_translation_model.py."
        )
    for index in missing:
        source_text = str(segments[index]["source_text"]).strip()
        try:
            translated = str(translator.translate(source_text)).strip()
        except Exception as exc:
            raise TranslationError(f"Dịch đoạn {index + 1} thất bại: {exc}") from exc
        if not translated:
            raise TranslationError(f"Argos trả về bản dịch rỗng ở đoạn {index + 1}.")
        segments[index]["vietnamese_translation"] = translated
    result["translation_metadata"] = {
        "status": "machine_translated_pending_human_review",
        "engine": "Argos Translate local zh→vi",
        "translated_segments": len(missing),
        "human_supplied_segments": len(segments) - len(missing),
        "semantic_review_required": True,
        "notice": "Bản dịch máy chưa được xác nhận chính xác; phải đối chiếu với nguồn trước khi duyệt.",
    }
    return result
