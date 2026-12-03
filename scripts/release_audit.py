from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from bqi_agent.editorial_approval import scripts_sha256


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

    idea = ideas[0]
    rank = int(idea["rank"])
    production = plan_file.parent / "production"
    formats: dict[str, Any] = {}
    reasons: list[str] = []

    for fmt in ("long", "short"):
        script_key = "long_video" if fmt == "long" else "short_video"
        script = (idea.get("scripts") or {}).get(script_key) or {}
        manifest_path = production / f"idea-{rank:02d}-{fmt}-manifest.json"
        video_path = production / f"idea-{rank:02d}-{fmt}" / f"preview-{fmt}.mp4"
        qc_path = video_path.with_suffix(".qc.json")
        manifest = _load(manifest_path) if manifest_path.is_file() else {}
        qc = _load(qc_path) if qc_path.is_file() else {}
        visuals_folder = production / f"idea-{rank:02d}-{fmt}"
        visuals_path = visuals_folder / "stock-footage-manifest.json"
        if not visuals_path.is_file():
            visuals_path = visuals_folder / "visuals-manifest.json"
        visuals = _load(visuals_path) if visuals_path.is_file() else {}
        scenes = script.get("sections") if fmt == "long" else script.get("beats")
        stock_files = visuals.get("files") or []
        stock_assets = visuals.get("assets") or []
        source_media = manifest.get("source_video_metadata") or {}
        original_source_present = (
            source_media.get("status") == "downloaded"
            and str(source_media.get("source_url", "")).startswith("https://")
            and Path(str(source_media.get("local_path", ""))).is_file()
            and Path(str(source_media.get("local_path", ""))).stat().st_size > 0
        )
        stock_footage_present = (
            visuals.get("asset_origin") == "licensed_stock_video_api"
            and int(visuals.get("downloaded_count", 0)) == len(scenes or [])
            and len(stock_files) == len(scenes or [])
            and len(stock_assets) == len(scenes or [])
            and all(Path(p).is_file() and Path(p).suffix.lower() == ".mp4" for p in stock_files)
            and all(
                (
                    asset.get("provider") == "Pixabay"
                    and asset.get("license") == "Pixabay Content License"
                    and str(asset.get("source_url", "")).startswith("https://pixabay.com/videos/")
                ) or (
                    asset.get("provider") == "Pexels"
                    and asset.get("license") == "Pexels License"
                    and str(asset.get("source_url", "")).startswith("https://www.pexels.com/video/")
                )
                for asset in stock_assets
            )
        )
        real_footage_present = original_source_present or stock_footage_present
        approval = script.get("approval") or {}
        expected_script_hash = scripts_sha256(idea.get("scripts") or {})
        script_approved = (
            script.get("status") == "approved"
            and approval.get("approval_method") == "automated_quality_gate"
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
            "natural_voice_passed": natural_voice_passed,
            "speaker_mapping_passed": speaker_mapping_passed,
            "technical_qc_passed": technical_qc_passed,
            "audio_present": audio_ok,
            "embedded_subtitles_present": subtitles_ok,
            "preview_exists": video_path.is_file() and video_path.stat().st_size > 0,
        }
        for key, label in (
            ("script_approved", f"{fmt}: kịch bản chưa vượt qua automated quality gate."),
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

    oauth_configured = all(bool(env.get(name)) for name in SECRET_NAMES)
    publishing_enabled = bool(config.get("publishing", {}).get("enabled", False))
    public_upload_allowed = env.get("BQI_ALLOW_PUBLIC_UPLOAD") == "YES"
    if not oauth_configured:
        reasons.append("Chưa cấu hình đủ 3 GitHub Actions Secrets OAuth YouTube.")
    if not publishing_enabled:
        reasons.append("publishing.enabled đang false trong config.json.")
    if not public_upload_allowed:
        reasons.append("Đăng công khai đang khóa; cần chủ kênh cho phép rõ ràng.")

    base_ready = all(
        item["script_approved"] and item["real_footage_present"] and item["natural_voice_passed"]
        and item["speaker_mapping_passed"] and item["technical_qc_passed"]
        and item["audio_present"] and item["embedded_subtitles_present"] and item["preview_exists"]
        for item in formats.values()
    )
    private_ready = base_ready and oauth_configured and publishing_enabled
    public_ready = private_ready and public_upload_allowed
    return {
        "status": "ready_for_public_upload" if public_ready else "ready_for_private_upload" if private_ready else "blocked",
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
