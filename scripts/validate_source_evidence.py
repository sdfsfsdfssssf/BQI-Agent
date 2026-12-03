from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit

SUPPORTED_SOURCE_HOSTS = {
    "bilibili.com", "www.bilibili.com", "m.bilibili.com",
    "youtube.com", "www.youtube.com", "youtu.be",
    "douyin.com", "www.douyin.com", "v.douyin.com",
}
from typing import Any


def validate_source_evidence(value: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(value, dict):
        return ["Gói source evidence phải là JSON object."]
    if not (str(value.get("matched_trend_title", "")).strip() or str(value.get("matched_trend_url", "")).strip()):
        errors.append("Cần matched_trend_title hoặc matched_trend_url để ghép đúng trend.")
    source_url = str(value.get("source_url", "")).strip()
    parsed_source_url = urlsplit(source_url)
    if parsed_source_url.scheme != "https" or (parsed_source_url.hostname or "").lower() not in SUPPORTED_SOURCE_HOSTS:
        errors.append("source_url phải là HTTPS từ Bilibili, YouTube hoặc Douyin (đúng host được downloader hỗ trợ).")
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
        errors.append("Cần download_authorization_basis (ví dụ: video do BQI sở hữu, giấy phép phù hợp hoặc văn bản cho phép từ chủ sở hữu).")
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
    parser = argparse.ArgumentParser(description="Validate a BQI source evidence JSON package before adding it to GitHub Secrets.")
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
    print("VALID SOURCE EVIDENCE: JSON and required source fields passed.")
    print("Copy the complete JSON object into GitHub Secret BQI_SOURCE_EVIDENCE_JSON.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
