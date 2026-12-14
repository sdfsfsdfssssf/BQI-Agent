from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit


def build_source_review_draft(
    *,
    trend_title: str,
    source_url: str,
    subtitle_check: dict[str, Any],
    platform: str = "Douyin",
) -> dict[str, Any] | None:
    """Create an explicitly unverified human-review worksheet from public captions.

    This is never production-ready evidence: it deliberately leaves translation,
    scene descriptions, speaker labels, and verification fields empty.
    """
    if not isinstance(subtitle_check, dict) or subtitle_check.get("status") != "public_subtitles_retrieved":
        return None
    try:
        parsed = urlsplit(str(source_url))
        host = (parsed.hostname or "").lower()
        valid_douyin_url = (
            parsed.scheme.lower() == "https"
            and host in {"douyin.com", "www.douyin.com", "v.douyin.com"}
            and parsed.username is None and parsed.password is None
            and parsed.port is None and not parsed.fragment
        )
    except ValueError:
        valid_douyin_url = False
    if not valid_douyin_url or str(platform).strip().casefold() != "douyin" or not str(trend_title).strip():
        return None
    tracks = subtitle_check.get("tracks")
    if not isinstance(tracks, list):
        return None
    track = next(
        (item for item in tracks if isinstance(item, dict) and str(item.get("language", "")).lower() in {"zh", "zh-cn", "zh-hans"}),
        next((item for item in tracks if isinstance(item, dict)), None),
    )
    if not track:
        return None
    cues = track.get("cues")
    if not isinstance(cues, list):
        return None

    segments: list[dict[str, Any]] = []
    for cue in cues:
        if not isinstance(cue, dict):
            continue
        source_text = str(cue.get("text") or "").strip()
        if not source_text:
            continue
        try:
            start = float(cue.get("start"))
            end = float(cue.get("end"))
        except (TypeError, ValueError):
            continue
        if start < 0 or end <= start:
            continue
        segments.append({
            "start_seconds": start,
            "end_seconds": end,
            "source_text": source_text,
            "vietnamese_translation": "",
            "visual_description": "",
            "speaker": "",
        })
        if len(segments) >= 40:
            break
    if len(segments) < 6:
        return None

    return {
        "draft_only": True,
        "matched_trend_title": str(trend_title).strip(),
        "matched_trend_url": source_url,
        "source_url": source_url,
        "platform": "Douyin",
        "source_language": str(track.get("language") or "zh-CN"),
        "working_title_vi": "",
        "content_verified": False,
        "verification_method": "",
        "rights_verified": False,
        "translation_metadata": {
            "status": "machine_translated_pending_human_review",
            "engine": "not_run",
            "notice": "Đây là phiếu rà soát từ phụ đề công khai; chưa xác minh nội dung, chưa dịch, chưa mô tả cảnh và chưa xác nhận quyền sử dụng.",
        },
        "segments": segments,
        "review_checklist": [
            "Mở video gốc và xác minh phụ đề khớp lời thoại, ngữ cảnh, tên riêng và số liệu.",
            "Điền bản dịch tiếng Việt cho từng phân đoạn và nhờ người rà soát.",
            "Điền mô tả hình ảnh thực tế tương ứng từng mốc thời gian; không đoán từ phụ đề.",
            "Xác định người nói từ video; không tự gán speaker nếu chưa rõ.",
            "Chỉ đặt content_verified=true sau khi hoàn tất đối chiếu nội dung.",
            "Xác minh riêng quyền sử dụng video/âm thanh trước khi tái sử dụng; phụ đề công khai không cấp quyền.",
        ],
    }
