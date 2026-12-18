from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from typing import Any


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value



def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_intake_assets(manifest: dict[str, Any], root: Path) -> dict[str, dict[str, Any]]:
    assets = manifest.get("assets")
    if manifest.get("status") != "downloaded_two_distinct_sources":
        raise ValueError("Intake status must be downloaded_two_distinct_sources.")
    if not isinstance(assets, list) or len(assets) != 2:
        raise ValueError("Intake manifest must contain exactly two assets.")

    # Validate the pair structure before inspecting files so duplicate or missing
    # formats are diagnosed independently of any later media-file problem.
    by_format: dict[str, dict[str, Any]] = {}
    for asset in assets:
        if not isinstance(asset, dict):
            raise ValueError("Each intake asset must be a JSON object.")
        fmt = str(asset.get("format") or "")
        if fmt not in {"long", "short"} or fmt in by_format:
            raise ValueError("Intake must contain exactly one long and one short asset.")
        by_format[fmt] = asset
    if set(by_format) != {"long", "short"}:
        raise ValueError("Intake must contain exactly one long and one short asset.")

    manifest_approved = manifest.get("production_use_approved") is True
    operator_attested = manifest.get("rights_confirmation") == "operator_attested_for_this_manual_run"
    if manifest_approved and not operator_attested:
        raise ValueError("Production approval requires the explicit operator rights attestation.")

    for fmt, asset in by_format.items():
        if str(asset.get("platform") or "").strip().casefold() != "douyin":
            raise ValueError(f"{fmt}: intake asset platform must be Douyin.")
        source_url = str(asset.get("source_url") or "").strip()
        try:
            parsed_url = urlsplit(source_url)
            host = (parsed_url.hostname or "").lower()
            port = parsed_url.port
        except ValueError as exc:
            raise ValueError(f"{fmt}: invalid Douyin source URL.") from exc
        if (parsed_url.scheme.lower() != "https" or host not in {"douyin.com", "www.douyin.com", "v.douyin.com"}
                or parsed_url.username is not None or parsed_url.password is not None
                or port is not None or parsed_url.fragment):
            raise ValueError(f"{fmt}: source URL must be a public HTTPS Douyin URL without credentials, custom port, or fragment.")
        source_id = str(asset.get("source_video_id") or "").strip()
        if not re.fullmatch(r"\\d{8,30}", source_id):
            raise ValueError(f"{fmt}: Douyin source video ID must contain 8–30 digits.")
        path_match = re.search(r"/video/(\\d{8,30})(?:/|$)", parsed_url.path)
        if path_match and path_match.group(1) != source_id:
            raise ValueError(f"{fmt}: source video ID does not match the URL.")
        asset_approved = asset.get("production_use_approved") is True
        if asset_approved != manifest_approved:
            raise ValueError(f"{fmt}: asset production approval conflicts with the intake manifest.")
        expected_name = f"{fmt}.mp4"
        if str(asset.get("filename") or "") != expected_name:
            raise ValueError(f"{fmt}: unexpected or unsafe media filename.")
        media = root / expected_name
        if not media.is_file() or media.stat().st_size <= 0:
            raise ValueError(f"{fmt}: downloaded MP4 is missing or empty.")
        try:
            expected_size = int(asset.get("size_bytes") or 0)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{fmt}: invalid recorded file size.") from exc
        if expected_size != media.stat().st_size:
            raise ValueError(f"{fmt}: MP4 size does not match intake manifest.")
        expected_hash = str(asset.get("sha256") or "").strip().casefold()
        if len(expected_hash) != 64 or _sha256(media) != expected_hash:
            raise ValueError(f"{fmt}: MP4 SHA-256 does not match intake manifest.")
        if not str(asset.get("source_video_id") or "").strip():
            raise ValueError(f"{fmt}: missing Douyin source video ID.")

    long_asset, short_asset = by_format["long"], by_format["short"]
    if str(long_asset["source_video_id"]) == str(short_asset["source_video_id"]):
        raise ValueError("Long and Short must have distinct Douyin video IDs.")
    if str(long_asset["source_url"]).rstrip("/").casefold() == str(short_asset["source_url"]).rstrip("/").casefold():
        raise ValueError("Long and Short must have distinct Douyin source URLs.")
    if str(long_asset["sha256"]).casefold() == str(short_asset["sha256"]).casefold():
        raise ValueError("Long and Short MP4 files must contain distinct content.")
    return by_format

def _build_source(asset: dict[str, Any], root: Path, title: str, manifest: dict[str, Any]) -> dict[str, Any]:
    filename = str(asset.get("filename") or "").strip()
    if filename not in {"long.mp4", "short.mp4"}:
        raise ValueError(f"Unexpected intake filename: {filename!r}")
    stem = Path(filename).stem
    transcript_path = root / "transcripts" / f"{stem}.transcript.zh.json"
    translation_path = root / "translations" / f"{stem}.bilingual.zh-vi.json"
    transcript = _load_json(transcript_path)
    translated = _load_json(translation_path) if translation_path.is_file() else {}
    translated_rows = translated.get("segments", [])
    translation_by_time = {}
    if isinstance(translated_rows, list):
        for row in translated_rows:
            if isinstance(row, dict):
                key = (round(float(row.get("start", 0)), 2), round(float(row.get("end", 0)), 2))
                translation_by_time[key] = str(row.get("text_vi") or "").strip()

    rows = transcript.get("segments")
    if not isinstance(rows, list):
        raise ValueError(f"Transcript segments missing: {transcript_path}")
    segments = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        source_text = str(row.get("text_zh") or "").strip()
        if not source_text:
            continue
        key = (round(float(row.get("start", 0)), 2), round(float(row.get("end", 0)), 2))
        segments.append({
            "start_seconds": round(float(row.get("start", 0)), 3),
            "end_seconds": round(float(row.get("end", 0)), 3),
            "source_text": source_text,
            "vietnamese_translation": translation_by_time.get(key, ""),
            "visual_description": "",
            "speaker": str(row.get("speaker") or ""),
            "speaker_assignment": str(row.get("speaker_assignment") or ""),
        })
        if len(segments) >= 60:
            break
    if len(segments) < 6:
        raise ValueError(f"{filename}: cần ít nhất 6 câu ASR để tạo phiếu duyệt; hiện có {len(segments)}.")

    manifest_authorized = manifest.get("production_use_approved") is True
    return {
        "source_url": str(asset.get("source_url") or ""),
        "platform": "Douyin",
        "source_language": "zh-CN",
        "source_video_id": str(asset.get("source_video_id") or ""),
        "source_sha256": str(asset.get("sha256") or ""),
        "source_size_bytes": int(asset.get("size_bytes") or 0),
        "source_origin_status": "unknown",
        "footage_type": "unknown",
        "creator_ai_label": "unknown",
        "human_visual_reviewed": False,
        "working_title_vi": title,
        "translation_metadata": {
            "status": "machine_translated_pending_human_review" if translated_rows else "human_supplied",
            "engine": str(translated.get("translation_engine") or "ASR only; translation not available"),
        },
        "segments": segments,
        "content_verified": False,
        "verification_method": "",
        # Download success is not evidence of copyright or reuse permission.
        # Carry forward only the explicit manual attestation recorded by intake.
        "download_authorized": (
            manifest_authorized
            and asset.get("production_use_approved") is True
            and str(manifest.get("rights_confirmation") or "") == "operator_attested_for_this_manual_run"
        ),
        "download_authorization_basis": str(asset.get("download_authorization_basis") or ""),
        "rights_attestation_status": (
            "operator_attested_not_independently_verified"
            if manifest_authorized
            and asset.get("production_use_approved") is True
            and str(manifest.get("rights_confirmation") or "") == "operator_attested_for_this_manual_run"
            else "not_authorized_or_internal_review_only"
        ),
    }


def build_review_package(root: Path) -> dict[str, Any]:
    manifest = _load_json(root / "douyin-intake-manifest.json")
    if manifest.get("source_policy") != "douyin_only":
        raise ValueError("Manifest must describe a Douyin-only intake.")
    by_format = _validate_intake_assets(manifest, root)
    long_source = _build_source(by_format["long"], root, "TIÊU ĐỀ VIDEO DÀI – CẦN BIÊN TẬP", manifest)
    short_source = _build_source(by_format["short"], root, "TIÊU ĐỀ SHORT – CẦN BIÊN TẬP", manifest)
    return {
        "schema_version": 2,
        "matched_trend_title": "",
        "matched_trend_url": "",
        "intake_status": "human_review_required",
        "long_video_source": long_source,
        "short_video_source": short_source,
        "review_notice": (
            "Phiếu được tạo tự động từ intake Douyin. Tải thành công và xác nhận quyền do người vận hành khai báo "
            "không thay thế việc kiểm tra nội dung, quyền sử dụng, bản dịch, người nói hoặc đồng bộ hình-lời. "
            "download_authorized chỉ được chuyển tiếp khi manifest intake ghi nhận xác nhận thủ công; "
            "đây là khai báo của người vận hành, không phải xác minh pháp lý độc lập. "
            "Không đưa vào production trước khi hoàn tất các trường còn trống và xác minh độc lập."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build an editable, non-approved source-evidence review package from a Douyin intake.")
    parser.add_argument("root", nargs="?", default="source-intake")
    parser.add_argument("--output", default="source-intake/source-evidence-review.json")
    args = parser.parse_args()
    root = Path(args.root)
    package = build_review_package(root)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(output),
        "status": package["intake_status"],
        "long_segments": len(package["long_video_source"]["segments"]),
        "short_segments": len(package["short_video_source"]["segments"]),
        "production_ready": False,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
