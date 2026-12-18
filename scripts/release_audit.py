from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from bqi_agent.editorial_approval import scripts_sha256
from bqi_agent.release_selection import select_release_candidate


SECRET_NAMES = ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return value


def build_release_audit(plan_path: str | Path, config_path: str | Path = "config.json",
                        environ: dict[str, str] | None = None) -> dict[str, Any]:
    env = os.environ if environ is None else environ
    plan_file = Path(plan_path)
    plan = _load(plan_file)
    config = _load(Path(config_path))
    ideas = plan.get("ideas") or []
    if not ideas:
        return {
            "status": "blocked", "publish_private_ready": False, "publish_public_ready": False,
            "reasons": ["Không có ý tưởng để đánh giá."], "formats": {},
            "oauth_configured": all(bool(env.get(name)) for name in SECRET_NAMES),
            "publishing_enabled": bool(config.get("publishing", {}).get("enabled", False)),
        }

    selected_idea = select_release_candidate(ideas)
    idea = selected_idea or ideas[0]
    rank = int(idea["rank"])
    production = plan_file.parent / "production"
    formats: dict[str, Any] = {}
    reasons: list[str] = []
    source_pair = (idea.get("scripts") or {}).get("source_evidence") or {}
    expected_source_urls = {
        "long": str((source_pair.get("long_video_source") or {}).get("source_url", "")).strip().rstrip("/"),
        "short": str((source_pair.get("short_video_source") or {}).get("source_url", "")).strip().rstrip("/"),
    }
    expected_source_ids = {
        "long": str((source_pair.get("long_video_source") or {}).get("source_video_id", "")).strip(),
        "short": str((source_pair.get("short_video_source") or {}).get("source_video_id", "")).strip(),
    }

    requested_format = str(env.get("BQI_PUBLISH_FORMAT", "both")).strip().lower()
    if requested_format not in {"long", "short", "both", "none"}:
        raise ValueError("BQI_PUBLISH_FORMAT must be long, short, both or none")
    formats_to_audit = ("long", "short") if requested_format in {"both", "none"} else (requested_format,)
    for fmt in formats_to_audit:
        script_key = "long_video" if fmt == "long" else "short_video"
        script = (idea.get("scripts") or {}).get(script_key) or {}
        manifest_path = production / f"idea-{rank:02d}-{fmt}-manifest.json"
        video_path = production / f"idea-{rank:02d}-{fmt}" / f"preview-{fmt}.mp4"
        qc_path = video_path.with_suffix(".qc.json")
        manifest = _load(manifest_path) if manifest_path.is_file() else {}
        qc = _load(qc_path) if qc_path.is_file() else {}
        source_media = manifest.get("source_video_metadata") or {}
        source_url = str(source_media.get("source_url", "")).strip()
        source_host = ""
        source_path = Path(str(source_media.get("local_path", "")))
        source_video_id = str(source_media.get("video_id", "")).strip()
        expected_source_url = expected_source_urls[fmt]
        source_hash = str(source_media.get("sha256", "")).strip().casefold()
        try:
            parsed_source_url = urlsplit(source_url)
            source_host = (parsed_source_url.hostname or "").lower()
            source_port = parsed_source_url.port
            source_url_valid = (
                parsed_source_url.scheme.lower() == "https"
                and source_host in {"douyin.com", "www.douyin.com", "v.douyin.com"}
                and parsed_source_url.username is None
                and parsed_source_url.password is None
                and source_port is None
                and not parsed_source_url.fragment
            )
        except ValueError:
            source_url_valid = False
        embedded_id = re.search(r"/video/(\d{8,30})(?:/|$)", urlsplit(source_url).path) if source_url_valid else None
        source_file_valid = source_path.is_file() and source_path.stat().st_size > 0
        if source_file_valid and re.fullmatch(r"[a-f0-9]{64}", source_hash):
            digest = hashlib.sha256()
            with source_path.open("rb") as source_stream:
                for chunk in iter(lambda: source_stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            source_hash_valid = digest.hexdigest() == source_hash
        else:
            source_hash_valid = False
        source_size = source_media.get("file_size_bytes")
        try:
            source_size_valid = int(source_size) == source_path.stat().st_size if source_file_valid else False
        except (TypeError, ValueError):
            source_size_valid = False
        original_source_present = (
            source_media.get("status") == "downloaded"
            and source_url_valid
            and expected_source_url
            and source_url.rstrip("/").casefold() == expected_source_url.casefold()
            and bool(expected_source_ids[fmt])
            and re.fullmatch(r"\d{8,30}", source_video_id) is not None
            and source_video_id == expected_source_ids[fmt]
            and (embedded_id is None or embedded_id.group(1) == source_video_id)
            and source_media.get("production_use_approved") is True
            and len(str(source_media.get("authorization_basis", "")).strip()) >= 8
            and source_file_valid
            and source_size_valid
            and source_hash_valid
        )
        real_footage_present = original_source_present
        approval = script.get("approval") or {}
        expected_script_hash = scripts_sha256(idea.get("scripts") or {})
        script_approved = (
            script.get("status") == "approved"
            and approval.get("approval_method") in {"hash_bound_human_editorial_review", "automated_quality_gate"}
            and approval.get("script_sha256") == expected_script_hash
            and manifest.get("script_sha256") == expected_script_hash
            and bool(approval.get("reviewer"))
            and bool(approval.get("approved_at"))
            and approval.get("passed") is True
            and bool(approval.get("checks"))
            and all((approval.get("checks") or {}).values())
        )
        voice_report = manifest.get("voice_render") or {}
        speaker_map = voice_report.get("speaker_voice_map") or {}
        unmapped_speakers = voice_report.get("unmapped_speakers_using_default_voice") or []
        speaker_mapping_passed = (
            voice_report.get("mode") == "speaker_mapped"
            and bool(speaker_map)
            and not unmapped_speakers
        )
        natural_voice_passed = str(manifest.get("voice_provider", "")).startswith("VieNeu-TTS v3 Turbo")
        technical_qc_passed = qc.get("passed_preview_technical_qc") is True
        audio_ok = (qc.get("checks") or {}).get("has_audio") is True
        subtitles_ok = (qc.get("checks") or {}).get("has_embedded_subtitles") is True
        formats[fmt] = {
            "script_approved": script_approved,
            "copyright_confirmation_required": False,
            "real_footage_present": real_footage_present,
            "source_video_id": source_video_id,
            "source_sha256": source_hash if source_hash_valid else "",
            "natural_voice_passed": natural_voice_passed,
            "speaker_mapping_passed": speaker_mapping_passed,
            "technical_qc_passed": technical_qc_passed,
            "audio_present": audio_ok,
            "embedded_subtitles_present": subtitles_ok,
            "preview_exists": video_path.is_file() and video_path.stat().st_size > 0,
        }
        for key, label in (
            ("script_approved", f"{fmt}: kịch bản chưa qua cổng duyệt chất lượng."),
            ("real_footage_present", f"{fmt}: thiếu footage thật đủ cho mọi cảnh."),
            ("natural_voice_passed", f"{fmt}: chưa có giọng VieNeu neural tự nhiên."),
            ("speaker_mapping_passed", f"{fmt}: thiếu ánh xạ giọng riêng cho từng nhân vật hoặc còn nhân vật dùng giọng mặc định."),
            ("technical_qc_passed", f"{fmt}: technical QC chưa đạt."),
            ("audio_present", f"{fmt}: chưa xác nhận có âm thanh."),
            ("embedded_subtitles_present", f"{fmt}: chưa xác nhận có phụ đề nhúng."),
            ("preview_exists", f"{fmt}: chưa có MP4 preview."),
        ):
            if not formats[fmt][key]:
                reasons.append(label)

    if not expected_source_urls["long"] or not expected_source_urls["short"] or expected_source_urls["long"].casefold() == expected_source_urls["short"].casefold():
        reasons.append("Hai định dạng chưa được gắn với hai URL Douyin khác nhau.")
    long_video_id = formats.get("long", {}).get("source_video_id", "")
    short_video_id = formats.get("short", {}).get("source_video_id", "")
    if requested_format in {"both", "none"} and (
        not long_video_id or not short_video_id or long_video_id == short_video_id
    ):
        reasons.append("Hai định dạng phải tải được hai video_id Douyin khác nhau; link rút gọn trỏ cùng video cũng bị chặn.")
    long_source_hash = formats.get("long", {}).get("source_sha256", "")
    short_source_hash = formats.get("short", {}).get("source_sha256", "")
    if requested_format in {"both", "none"} and (
        not long_source_hash or not short_source_hash or long_source_hash == short_source_hash
    ):
        reasons.append("Hai định dạng phải dùng hai tệp nguồn có SHA-256 khác nhau.")
    oauth_configured = all(bool(env.get(name)) for name in SECRET_NAMES)
    publishing_enabled = bool(config.get("publishing", {}).get("enabled", False))
    public_upload_allowed = env.get("BQI_ALLOW_PUBLIC_UPLOAD") == "YES"
    if not oauth_configured:
        reasons.append("Chưa cấu hình đủ 3 GitHub Actions Secrets OAuth YouTube.")
    if not publishing_enabled:
        reasons.append("publishing.enabled đang false trong config.json.")
    if not public_upload_allowed:
        reasons.append("Đăng công khai đang khóa; cần chủ kênh cho phép rõ ràng.")

    pair_integrity_passed = True
    if requested_format in {"both", "none"}:
        pair_integrity_passed = (
            bool(long_video_id) and bool(short_video_id) and long_video_id != short_video_id
            and bool(long_source_hash) and bool(short_source_hash) and long_source_hash != short_source_hash
            and bool(expected_source_urls["long"]) and bool(expected_source_urls["short"])
            and expected_source_urls["long"].casefold() != expected_source_urls["short"].casefold()
        )
    base_ready = pair_integrity_passed and all(
        item["script_approved"] and item["real_footage_present"] and item["natural_voice_passed"]
        and item["speaker_mapping_passed"] and item["technical_qc_passed"]
        and item["audio_present"] and item["embedded_subtitles_present"] and item["preview_exists"]
        for item in formats.values()
    )
    private_ready = base_ready and oauth_configured and publishing_enabled
    public_ready = private_ready and public_upload_allowed
    return {
        "status": "ready_for_public_upload" if public_ready else "ready_for_private_upload" if private_ready else "blocked",
        "selected_rank": rank if selected_idea is not None else None,
        "publish_private_ready": private_ready,
        "publish_public_ready": public_ready,
        "oauth_configured": oauth_configured,
        "publishing_enabled": publishing_enabled,
        "formats": formats,
        "reasons": reasons,
        "notice": (
            "Cổng xác nhận bản quyền thủ công riêng đã tắt theo cấu hình chủ kênh. "
            "Hệ thống chỉ giữ metadata giấy phép nhà cung cấp; báo cáo không xác nhận quyền sở hữu, "
            "sự cho phép, quyền hình ảnh hoặc tuân thủ chính sách nền tảng."
        ),
    }


def write_report(report: dict[str, Any], output_dir: str | Path = "output") -> tuple[Path, Path]:
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    json_path = folder / "release-readiness.json"
    md_path = folder / "release-readiness.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# BQI Agent – Release readiness", "",
        f"- Trạng thái: **{report['status']}**",
        f"- Có thể upload private: **{'Có' if report['publish_private_ready'] else 'Không'}**",
        f"- Có thể publish public: **{'Có' if report['publish_public_ready'] else 'Không'}**",
        f"- OAuth đã cấu hình: **{'Có' if report['oauth_configured'] else 'Không'}**",
        f"- Publishing bật trong config: **{'Có' if report['publishing_enabled'] else 'Không'}**", "",
        "## Kiểm tra theo định dạng",
    ]
    for fmt, checks in report.get("formats", {}).items():
        lines.append(f"### {fmt.title()}")
        for key, value in checks.items():
            lines.append(f"- {key}: {'PASS' if value else 'BLOCK'}")
    lines += ["", "## Lý do còn bị chặn"]
    lines += [f"- {reason}" for reason in report.get("reasons", [])] or ["- Không có."]
    lines += ["", report.get("notice", "")]
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with Path(output_path).open("a", encoding="utf-8") as output:
            output.write("public_ready=" + ("true" if report.get("publish_public_ready") else "false") + "\n")
    return json_path, md_path


def main() -> int:
    plans = sorted(Path("output").glob("plan-*.json"))
    if not plans:
        env = os.environ
        try:
            config = _load(Path("config.json"))
            publishing_enabled = bool(config.get("publishing", {}).get("enabled", False))
        except (OSError, ValueError, json.JSONDecodeError):
            publishing_enabled = False
        report = {
            "status": "not_evaluated", "publish_private_ready": False, "publish_public_ready": False,
            "oauth_configured": all(bool(env.get(name)) for name in SECRET_NAMES),
            "publishing_enabled": publishing_enabled, "formats": {},
            "reasons": ["Chưa có content plan; release audit chưa thể đánh giá. Xem lỗi ở bước research/tests."],
            "notice": "Không có plan không đồng nghĩa đủ điều kiện phát hành; upload vẫn bị khóa.",
        }
        paths = write_report(report)
        print("Release audit: not_evaluated (no plan; upload remains blocked)")
        print(f"Reports: {paths[0]}, {paths[1]}")
        return 0
    report = build_release_audit(plans[-1])
    paths = write_report(report)
    print(f"Release audit: {report['status']}")
    print(f"Private upload ready: {report['publish_private_ready']}")
    print(f"Public publish ready: {report['publish_public_ready']}")
    for reason in report["reasons"]:
        print(f"BLOCK: {reason}")
    print(f"Reports: {paths[0]}, {paths[1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
