from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

SUPPORTED_SOURCE_HOSTS = {
    "bilibili.com", "www.bilibili.com", "m.bilibili.com",
    "youtube.com", "www.youtube.com", "youtu.be",
    "douyin.com", "www.douyin.com", "v.douyin.com",
    "kuaishou.com", "www.kuaishou.com", "v.kuaishou.com",
    "vimeo.com", "www.vimeo.com", "player.vimeo.com",
    "dailymotion.com", "www.dailymotion.com", "dai.ly",
    "archive.org", "www.archive.org",
    "commons.wikimedia.org",
}


def validate_source_evidence(value: Any) -> list[str]:
    """Validate one evidence object or a non-empty collection of independent packages."""
    if isinstance(value, list):
        if not value:
            return ["Danh sách source evidence không được rỗng."]
        errors: list[str] = []
        seen_titles: set[str] = set()
        seen_urls: set[str] = set()
        for index, package in enumerate(value, start=1):
            package_errors = _validate_source_evidence_object(package)
            errors.extend(f"Gói nguồn {index}: {error}" for error in package_errors)
            if isinstance(package, dict):
                title = str(package.get("matched_trend_title", "")).strip().casefold()
                trend_url = str(package.get("matched_trend_url", "")).strip()
                if title and title in seen_titles:
                    errors.append(f"Gói nguồn {index}: matched_trend_title bị trùng với gói khác.")
                if trend_url and trend_url in seen_urls:
                    errors.append(f"Gói nguồn {index}: matched_trend_url bị trùng với gói khác.")
                if title:
                    seen_titles.add(title)
                if trend_url:
                    seen_urls.add(trend_url)
        return errors
    return _validate_source_evidence_object(value)


def _validate_source_evidence_object(value: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(value, dict):
        return ["Gói source evidence phải là JSON object."]
    if not (str(value.get("matched_trend_title", "")).strip() or str(value.get("matched_trend_url", "")).strip()):
        errors.append("Cần matched_trend_title hoặc matched_trend_url để ghép đúng trend.")
    source_url = str(value.get("source_url", "")).strip()
    try:
        parsed_source_url = urlsplit(source_url)
        source_host = (parsed_source_url.hostname or "").lower()
        source_port = parsed_source_url.port
        invalid_source_url = (
            parsed_source_url.scheme.lower() != "https"
            or source_host not in SUPPORTED_SOURCE_HOSTS
            or parsed_source_url.username is not None
            or parsed_source_url.password is not None
            or source_port is not None
            or bool(parsed_source_url.fragment)
        )
    except ValueError:
        invalid_source_url = True
    if invalid_source_url:
        errors.append(
            "source_url phải dùng HTTPS và host công khai được downloader hỗ trợ; "
            "không chấp nhận thông tin đăng nhập, cổng tùy chỉnh hoặc fragment."
        )
    if not str(value.get("platform", "")).strip():
        errors.append("Thiếu platform.")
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
    metadata = value.get("translation_metadata") or {}
    if not isinstance(metadata, dict) or metadata.get("status") not in {"human_supplied", "human_reviewed"}:
        errors.append("Bản dịch phải được cung cấp hoặc rà soát bởi người; bản dịch máy chưa duyệt không đủ điều kiện đăng.")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate one or more BQI source evidence JSON packages.")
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
