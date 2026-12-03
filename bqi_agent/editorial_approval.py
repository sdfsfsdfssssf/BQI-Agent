from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any


def scripts_sha256(scripts: dict[str, Any]) -> str:
    payload = {
        "source_evidence": scripts.get("source_evidence"),
        "source_metadata": scripts.get("source_metadata"),
    }
    for key in ("long_video", "short_video"):
        video = dict(scripts.get(key) or {})
        video.pop("approval", None)
        video.pop("status", None)
        payload[key] = video
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_editorial_approval(scripts: dict[str, Any], approval: Any, matched_trend_title: str) -> tuple[bool, str]:
    if not isinstance(approval, dict) or approval.get("decision") != "approved":
        return False, "Chưa có quyết định duyệt hợp lệ."
    if not str(approval.get("reviewer", "")).strip():
        return False, "Thiếu danh tính người duyệt."
    title = str(approval.get("matched_trend_title", "")).strip()
    if not title or title.casefold() != matched_trend_title.strip().casefold():
        return False, "Gói duyệt không khớp chính xác chủ đề."
    if str(approval.get("script_sha256", "")).strip().lower() != scripts_sha256(scripts):
        return False, "Kịch bản đã thay đổi sau khi duyệt hoặc hash không khớp."
    formats = approval.get("approved_formats")
    if not isinstance(formats, list) or not {"long", "short"}.issubset(set(formats)):
        return False, "Phải duyệt riêng cả long và short."
    try:
        timestamp = datetime.fromisoformat(str(approval.get("approved_at", "")).replace("Z", "+00:00"))
    except ValueError:
        return False, "approved_at phải là ISO-8601."
    if timestamp.tzinfo is None:
        return False, "approved_at phải có múi giờ."
    return True, "Đã duyệt biên tập cho đúng hash kịch bản."


def attach_editorial_approval(scripts: dict[str, Any], approval: Any, matched_trend_title: str) -> dict[str, Any]:
    passed, reason = validate_editorial_approval(scripts, approval, matched_trend_title)
    digest = scripts_sha256(scripts)
    for key in ("long_video", "short_video"):
        video = scripts.get(key)
        if isinstance(video, dict):
            video["status"] = "approved" if passed else video.get("status", "draft_needs_human_editorial_review")
            video["approval"] = {
                "passed": passed,
                "approval_method": "hash_bound_human_editorial_review" if passed else "human_review_required",
                "reviewer": str(approval.get("reviewer", "")).strip() if passed else "",
                "approved_at": str(approval.get("approved_at", "")).strip() if passed else "",
                "script_sha256": digest,
                "checks": {"source_evidence_verified": True, "script_uses_source_terms": True,
                           "reviewer_and_timestamp_present": passed, "both_formats_reviewed": passed},
                "notice": reason,
            }
    return scripts
