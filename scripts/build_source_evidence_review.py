from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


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
            "source_text": source_text,
            "vietnamese_translation": translation_by_time.get(key, ""),
            "visual_description": "",
            "speaker": "",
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
    assets = manifest.get("assets")
    if manifest.get("source_policy") != "douyin_only" or not isinstance(assets, list):
        raise ValueError("Manifest must describe a Douyin-only intake.")
    by_format = {str(item.get("format")): item for item in assets if isinstance(item, dict)}
    if set(by_format) != {"long", "short"}:
        raise ValueError("Manifest must contain separate long and short assets.")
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
