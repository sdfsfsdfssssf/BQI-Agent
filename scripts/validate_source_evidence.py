from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from bqi_agent.rights import asset_rights_review_passed
from bqi_agent.source_downloader import COMMONS_LICENSES

SUPPORTED_SOURCE_HOSTS = {"douyin.com", "www.douyin.com", "v.douyin.com"}


def validate_source_evidence(value: Any) -> list[str]:
    """Require two independent, fully verified Douyin assets for long and short."""
    if isinstance(value, list):
        if not value or not all(isinstance(package, dict) for package in value):
            return ["Source evidence array phải chứa ít nhất một JSON object hợp lệ."]
        errors = []
        for index, package in enumerate(value, start=1):
            errors.extend(f"Gói {index}: {error}" for error in validate_source_evidence(package))
        return errors
    if not isinstance(value, dict):
        return ["Source evidence phải là JSON object chứa long_video_source và short_video_source."]
    long_source = value.get("long_video_source")
    short_source = value.get("short_video_source")
    if not isinstance(long_source, dict) or not isinstance(short_source, dict):
        return ["Cần hai object long_video_source và short_video_source độc lập."]
    title = str(value.get("matched_trend_title", "")).strip()
    trend_url = str(value.get("matched_trend_url", "")).strip()
    # Trend metadata is optional for a complete owner-supplied source pair.
    # The pipeline labels such intake as owner_supplied_source, not a trend discovery.
    errors = []
    for label, source in (("Video dài", long_source), ("Short", short_source)):
        package = dict(source)
        package.setdefault("matched_trend_title", title)
        package.setdefault("matched_trend_url", trend_url)
        errors.extend(f"{label}: {error}" for error in _validate_source_evidence_object(package))
    long_url = str(long_source.get("source_url", "")).strip().rstrip("/")
    short_url = str(short_source.get("source_url", "")).strip().rstrip("/")
    if not long_url or not short_url or long_url.casefold() == short_url.casefold():
        errors.append("Video dài và Short phải có hai source_url độc lập khác nhau.")
    long_media = str(long_source.get("media_download_url", "")).strip().rstrip("/")
    short_media = str(short_source.get("media_download_url", "")).strip().rstrip("/")
    if long_media and short_media and long_media.casefold() == short_media.casefold():
        errors.append("Video dài và Short không được dùng cùng media_download_url.")

    def source_ids(source: dict[str, Any]) -> tuple[str, str]:
        explicit = str(source.get("source_video_id") or "").strip()
        try:
            path = urlsplit(str(source.get("source_url") or "")).path
        except ValueError:
            path = ""
        match = re.search(r"/video/(\d+)", path)
        path_id = match.group(1) if match else ""
        return explicit, path_id

    long_explicit, long_path_id = source_ids(long_source)
    short_explicit, short_path_id = source_ids(short_source)
    if long_explicit and long_path_id and long_explicit != long_path_id:
        errors.append("source_video_id của video dài không khớp ID trong source_url.")
    if short_explicit and short_path_id and short_explicit != short_path_id:
        errors.append("source_video_id của Short không khớp ID trong source_url.")
    long_id = long_explicit or long_path_id
    short_id = short_explicit or short_path_id
    if long_id and short_id and long_id == short_id:
        errors.append("Video dài và Short phải có hai source_video_id Douyin khác nhau.")

    long_asset = long_source.get("github_release_asset")
    short_asset = short_source.get("github_release_asset")
    if isinstance(long_asset, dict) and isinstance(short_asset, dict):
        same_asset = (
            str(long_asset.get("tag_name", "")).strip() == str(short_asset.get("tag_name", "")).strip()
            and str(long_asset.get("asset_name", "")).strip() == str(short_asset.get("asset_name", "")).strip()
        )
        same_bytes = (
            str(long_asset.get("sha256", "")).strip().lower()
            == str(short_asset.get("sha256", "")).strip().lower()
        )
        if same_asset or same_bytes:
            errors.append("Video dài và Short không được trỏ tới cùng một GitHub Release asset hoặc cùng nội dung tệp.")
    return errors

def _validate_source_evidence_object(value: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(value, dict):
        return ["Gói source evidence phải là JSON object."]
    source_url = str(value.get("source_url", "")).strip()
    platform = str(value.get("platform", "")).strip().casefold()
    source_path = ""
    source_id_required = platform == "douyin"
    if platform == "douyin":
        try:
            parsed = urlsplit(source_url)
            source_path = parsed.path
            source_host = (parsed.hostname or "").lower()
            source_port = parsed.port
            invalid_source_url = (
                parsed.scheme.lower() != "https" or source_host not in SUPPORTED_SOURCE_HOSTS
                or parsed.username is not None or parsed.password is not None
                or source_port is not None or bool(parsed.fragment)
            )
        except ValueError:
            invalid_source_url = True
        if invalid_source_url:
            errors.append(
                "source_url phải là HTTPS từ Douyin (douyin.com, www.douyin.com hoặc v.douyin.com); "
                "không chấp nhận nền tảng khác, thông tin đăng nhập, cổng tùy chỉnh hoặc fragment."
            )
    elif platform in {"wikimedia commons", "wikimedia_commons", "commons"}:
        try:
            parsed = urlsplit(source_url)
            media = urlsplit(str(value.get("media_download_url", "")).strip())
            invalid_page = (
                parsed.scheme.lower() != "https" or parsed.hostname != "commons.wikimedia.org"
                or not re.fullmatch(r"/wiki/File:[^?#]+", parsed.path)
                or parsed.username is not None or parsed.password is not None
                or parsed.port is not None or bool(parsed.fragment)
            )
            invalid_media = (
                media.scheme.lower() != "https" or media.hostname != "upload.wikimedia.org"
                or media.username is not None or media.password is not None or media.port is not None
                or not media.path.lower().endswith((".mp4", ".webm", ".mov", ".mkv"))
            )
        except ValueError:
            invalid_page = invalid_media = True
        if invalid_page:
            errors.append("Commons source_url phải là HTTPS trang File: chính thức trên commons.wikimedia.org.")
        if invalid_media:
            errors.append("media_download_url phải là URL tệp video trực tiếp từ upload.wikimedia.org.")
        license_id = str(value.get("license", "")).strip()
        if license_id not in COMMONS_LICENSES or value.get("license_url") != COMMONS_LICENSES.get(license_id):
            errors.append("Commons phải khai báo giấy phép CC BY/CC BY-SA 3.0 hoặc 4.0 với URL chuẩn khớp.")
        if not str(value.get("creator", "")).strip():
            errors.append("Commons thiếu creator.")
        if not str(value.get("attribution", "")).strip():
            errors.append("Commons thiếu attribution.")
        if not asset_rights_review_passed(value):
            errors.append("Commons cần rights_review được người kiểm tra phê duyệt, có thời gian, căn cứ và clearance.")
    else:
        errors.append("platform phải là Douyin hoặc Wikimedia Commons.")
    source_video_id = str(value.get("source_video_id") or "").strip()
    if source_id_required and not source_video_id:
        match = re.search(r"/video/(\d+)", source_path) if source_path else None
        source_video_id = match.group(1) if match else ""
    if source_id_required and not re.fullmatch(r"\d{8,30}", source_video_id):
        errors.append("Cần source_video_id dạng số (8–30 chữ số), nhất là khi source_url là link rút gọn v.douyin.com.")

    if platform == "douyin":
        origin_status = str(value.get("source_origin_status", "identified")).strip().casefold()
        if origin_status not in {"identified", "unknown"}:
            errors.append("source_origin_status phải là identified hoặc unknown; unknown không được suy diễn thành identified.")
        if origin_status == "unknown" and not source_url:
            errors.append("Nguồn gốc có thể unknown, nhưng vẫn cần source_url Douyin công khai làm địa chỉ truy xuất.")
    footage_type = str(value.get("footage_type", "")).strip().casefold()
    if footage_type not in {"live_action", "animation", "ai_generated", "unknown"}:
        errors.append("footage_type phải là live_action, animation, ai_generated hoặc unknown.")
    creator_ai_label = str(value.get("creator_ai_label", "")).strip().casefold()
    if creator_ai_label not in {"not_ai_generated", "ai_generated", "unknown"}:
        errors.append("creator_ai_label phải là not_ai_generated, ai_generated hoặc unknown.")
    if value.get("human_visual_reviewed") is not True:
        errors.append("human_visual_reviewed phải là true sau khi người kiểm tra trực tiếp footage; metadata không đủ để xác nhận.")
    title = str(value.get("working_title_vi", "")).strip()
    if not 10 <= len(title) <= 90:
        errors.append("working_title_vi phải dài 10–90 ký tự.")
    if value.get("content_verified") is not True:
        errors.append("content_verified phải là true sau khi đối chiếu nội dung nguồn.")
    if not str(value.get("verification_method", "")).strip():
        errors.append("Thiếu verification_method.")
    if value.get("download_authorized") is not True:
        errors.append("download_authorized phải là true cho video nguồn được phép tải và biên tập.")
    if len(str(value.get("download_authorization_basis", "")).strip()) < 8:
        errors.append("Cần download_authorization_basis ghi căn cứ thật cho quyền tải và tái sử dụng.")
    segments = value.get("segments")
    if not isinstance(segments, list) or len(segments) < 6:
        errors.append("Cần tối thiểu 6 segments.")
        segments = []
    for index, segment in enumerate(segments, start=1):
        if not isinstance(segment, dict):
            errors.append(f"Segment {index} phải là JSON object.")
            continue
        for field in ("source_text", "vietnamese_translation", "visual_description", "speaker"):
            if not str(segment.get(field, "")).strip():
                errors.append(f"Segment {index} thiếu {field}.")
    release_asset = value.get("github_release_asset")
    if release_asset is not None:
        if not isinstance(release_asset, dict):
            errors.append("github_release_asset phải là JSON object.")
        else:
            tag = str(release_asset.get("tag_name") or "").strip()
            asset_name = str(release_asset.get("asset_name") or "").strip()
            checksum = str(release_asset.get("sha256") or "").strip().lower()
            if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", tag):
                errors.append("github_release_asset.tag_name không hợp lệ.")
            if (not asset_name or asset_name != Path(asset_name).name
                    or Path(asset_name).suffix.lower() not in {".mp4", ".mov", ".mkv", ".webm"}):
                errors.append("github_release_asset.asset_name phải là tên tệp video đơn, không chứa đường dẫn.")
            if not re.fullmatch(r"[a-f0-9]{64}", checksum):
                errors.append("github_release_asset.sha256 phải là SHA-256 gồm 64 ký tự hex.")
    metadata = value.get("translation_metadata") or {}
    if not isinstance(metadata, dict) or metadata.get("status") not in {"human_supplied", "human_reviewed"}:
        errors.append("Bản dịch phải được cung cấp hoặc rà soát bởi người; bản dịch máy chưa duyệt không đủ điều kiện đăng.")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate one or more BQI Douyin-first source evidence JSON packages.")
    parser.add_argument("path", nargs="?", default="input/source_evidence.json")
    args = parser.parse_args()
    path = Path(args.path)
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"INVALID: cannot read valid JSON from {path}: {type(exc).__name__}: {exc}")
        return 1
    errors = validate_source_evidence(value)
    if errors:
        print("INVALID SOURCE EVIDENCE:")
        for error in errors:
            print(f"- {error}")
        return 1
    count = len(value) if isinstance(value, list) else 1
    print(f"VALID SOURCE EVIDENCE: {count} independent package(s) passed.")
    print("Discovery metadata is never treated as proof of source content or reuse authorization.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
