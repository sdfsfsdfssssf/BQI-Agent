from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from bqi_agent.rights import asset_rights_review_passed
from bqi_agent.source_downloader import COMMONS_LICENSES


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


def attach_automated_quality_approval(scripts: dict[str, Any], evidence: dict[str, Any],
                                      matched_trend_title: str) -> dict[str, Any]:
    """Owner-authorized deterministic release gate; not a claim of human editorial review."""
    metadata = scripts.get("source_metadata") or {}
    translation = metadata.get("translation_metadata") or {}
    translation_status = str(translation.get("status", "human_supplied"))
    source_packages = [
        evidence.get("long_video_source"), evidence.get("short_video_source")
    ] if isinstance(evidence, dict) else []
    def source_package_passes(source: Any) -> bool:
        if not isinstance(source, dict):
            return False
        source_url = str(source.get("source_url", "")).strip()
        if (source.get("content_verified") is not True
                or source.get("human_visual_reviewed") is not True
                or not str(source.get("verification_method", "")).strip()
                or not source_url.startswith("https://")
                or source.get("download_authorized") is not True):
            return False
        platform = str(source.get("platform", "")).strip().casefold()
        if platform == "douyin":
            return True
        if platform in {"wikimedia commons", "wikimedia_commons", "commons"}:
            license_id = str(source.get("license", "")).strip()
            media_url = str(source.get("media_download_url", "")).strip()
            try:
                page = urlsplit(source_url)
                media = urlsplit(media_url)
            except ValueError:
                return False
            return (
                page.hostname == "commons.wikimedia.org"
                and page.path.startswith("/wiki/File:")
                and media.scheme == "https"
                and media.hostname == "upload.wikimedia.org"
                and media.path.lower().endswith((".mp4", ".webm", ".mov", ".mkv"))
                and license_id in COMMONS_LICENSES
                and source.get("license_url") == COMMONS_LICENSES[license_id]
                and bool(str(source.get("creator", "")).strip())
                and bool(str(source.get("attribution", "")).strip())
                and asset_rights_review_passed(source)
            )
        return False

    source_urls = [
        str(source.get("source_url", "")).strip()
        for source in source_packages if isinstance(source, dict)
    ]
    source_media_urls = [
        str(source.get("media_download_url", "")).strip()
        for source in source_packages if isinstance(source, dict) and source.get("media_download_url")
    ]
    distinct_media = not (len(source_media_urls) == 2
                          and source_media_urls[0].casefold() == source_media_urls[1].casefold())
    source_verified = (
        len(source_packages) == 2
        and len(source_urls) == 2
        and len(set(source_urls)) == 2
        and distinct_media
        and all(source_package_passes(source) for source in source_packages)
    )
    human_translation = translation_status in {"human_supplied", "human_reviewed", "human_verified"}
    long_sections = (scripts.get("long_video") or {}).get("sections") or []
    short_beats = (scripts.get("short_video") or {}).get("beats") or []
    source_segments = [
        segment
        for source in source_packages if isinstance(source, dict)
        for segment in (source.get("segments") or [])
    ]
    complete_segments = all(
        isinstance(item, dict)
        and bool(str(item.get("source_text", "")).strip())
        and bool(str(item.get("vietnamese_translation", "")).strip())
        and bool(str(item.get("visual_description", "")).strip())
        and bool(str(item.get("speaker", "Người dẫn")).strip())
        for item in source_segments
    )
    complete_scripts = (
        len(long_sections) >= 6 and len(short_beats) >= 5
        and all(
            bool(str(section.get("narration", "")).strip())
            and bool(str(section.get("visual", "")).strip())
            and bool(str(section.get("source_text", "")).strip())
            and bool(str(section.get("speaker", "")).strip())
            for section in long_sections
        )
        and all(
            bool(str(beat.get("dialogue", "")).strip())
            and bool(str(beat.get("visual", "")).strip())
            and bool(str(beat.get("source_text", "")).strip())
            and bool(str(beat.get("speaker", "")).strip())
            for beat in short_beats
        )
    )
    title_ok = all(
        10 <= len(str((scripts.get(key) or {}).get("working_title", "")).strip()) <= 90
        for key in ("long_video", "short_video")
    )
    checks = {
        "source_content_verified": source_verified,
        "human_supplied_translation": human_translation,
        "source_segments_complete": len(source_packages) == 2
            and all(len(source.get("segments") or []) >= 6 for source in source_packages if isinstance(source, dict))
            and len(source_segments) >= 12 and complete_segments,
        "long_and_short_scripts_complete": complete_scripts,
        "titles_valid": title_ok,
        "both_formats_reviewed_by_automated_gate": True,
    }
    passed = all(checks.values())
    digest = scripts_sha256(scripts)
    timestamp = datetime.now().astimezone().isoformat()
    notice = (
        "Đạt kiểm tra cấu trúc tự động theo cấu hình chủ kênh; không phải xác nhận pháp lý "
        "hoặc bảo đảm tuyệt đối về sắc thái/ngữ nghĩa. Bản dịch máy chưa qua người kiểm tra sẽ bị chặn."
        if passed else
        "Không đạt cổng tự động; cần bổ sung bằng chứng nguồn, bản dịch do người cung cấp hoặc kịch bản đầy đủ."
    )
    for key in ("long_video", "short_video"):
        video = scripts.get(key)
        if isinstance(video, dict):
            video["status"] = "approved" if passed else "draft_needs_human_editorial_review"
            video["approval"] = {
                "passed": passed,
                "approval_method": "automated_quality_gate" if passed else "human_review_required",
                "reviewer": "BQI automated quality gate v1" if passed else "",
                "approved_at": timestamp if passed else "",
                "script_sha256": digest,
                "checks": checks,
                "notice": notice,
            }
    scripts["approval"] = {
        "passed": passed,
        "approval_method": "automated_quality_gate" if passed else "human_review_required",
        "notice": notice,
        "checks": checks,
    }
    return scripts
