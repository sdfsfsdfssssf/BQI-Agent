from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import ROOT
from .bilibili_subtitles import fetch_bilibili_public_subtitles
from .qc import quality_report
from .research import collect
from .scoring import rank_items
from .production import prepare_production_package
from .visuals import create_visual_package
from .render import render_preview
from .media_qc import save_video_qc
from .voice import synthesize_plan_item
from .stock_media import create_stock_footage_package
from .source_adaptation import build_source_led_scripts, SourceAdaptationError
from .translation import translate_source_evidence, TranslationError
from .editorial_approval import attach_editorial_approval, attach_automated_quality_approval, scripts_sha256
from .render_stock import render_stock_preview
from .source_review import build_source_review_draft
from .original_fallback import build_original_trend_scripts


def _source_evidence_ready(item: dict[str, Any]) -> bool:
    """Require source-content verification, but not a separate copyright confirmation step."""
    evidence = item.get("source_evidence")
    if not isinstance(evidence, dict):
        return False
    segments = evidence.get("segments")
    if not (
        str(evidence.get("source_url", "")).strip().startswith("https://")
        and bool(str(evidence.get("platform", "")).strip())
        and evidence.get("content_verified") is True
        and bool(str(evidence.get("verification_method", "")).strip())
        and 10 <= len(str(evidence.get("working_title_vi", "")).strip()) <= 90
        and isinstance(segments, list)
        and len(segments) >= 6
    ):
        return False
    return all(
        isinstance(segment, dict)
        and bool(str(segment.get("source_text", "")).strip())
        and bool(str(segment.get("visual_description", "")).strip())
        for segment in segments
    )



def _load_external_source_evidence() -> dict[str, Any] | None:
    """Load source evidence safely; malformed optional secrets degrade to research-only mode."""
    secret_payload = os.environ.get("BQI_SOURCE_EVIDENCE_JSON", "").strip()
    candidates: list[tuple[str, str]] = []
    if secret_payload:
        candidates.append(("BQI_SOURCE_EVIDENCE_JSON", secret_payload))
    source_path = Path(os.environ.get("BQI_SOURCE_EVIDENCE_PATH", ROOT / "input/source_evidence.json"))
    if source_path.is_file():
        try:
            candidates.append((str(source_path), source_path.read_text(encoding="utf-8").strip()))
        except OSError as exc:
            print(f"SOURCE EVIDENCE WARNING: cannot read {source_path}: {type(exc).__name__}: {exc}")
    for label, payload in candidates:
        if not payload:
            print(f"SOURCE EVIDENCE WARNING: {label} is empty; trying next source.")
            continue
        try:
            evidence = json.loads(payload)
            # Support a JSON string containing an escaped JSON object, common when
            # secrets are copied through an extra quoting layer.
            if isinstance(evidence, str):
                evidence = json.loads(evidence)
        except json.JSONDecodeError as exc:
            print(f"SOURCE EVIDENCE WARNING: {label} is invalid JSON at line {exc.lineno}, column {exc.colno}; trying fallback.")
            continue
        if isinstance(evidence, dict):
            return evidence
        print(f"SOURCE EVIDENCE WARNING: {label} must contain a JSON object; trying fallback.")
    print("SOURCE EVIDENCE UNAVAILABLE: use original metadata-only commentary fallback; never fabricate source transcripts or claim source-video translation.")
    return None


def _load_editorial_approval() -> dict[str, Any] | None:
    secret_payload = os.environ.get("BQI_EDITORIAL_APPROVAL_JSON", "").strip()
    if secret_payload:
        try:
            approval = json.loads(secret_payload)
        except json.JSONDecodeError as exc:
            raise ValueError("BQI_EDITORIAL_APPROVAL_JSON không phải JSON hợp lệ.") from exc
    else:
        approval_path = Path(os.environ.get("BQI_EDITORIAL_APPROVAL_PATH", ROOT / "input/editorial_approval.json"))
        if not approval_path.is_file():
            return None
        try:
            approval = json.loads(approval_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Không đọc được gói duyệt biên tập: {approval_path}: {exc}") from exc
    if not isinstance(approval, dict):
        raise ValueError("Gói duyệt biên tập phải là một JSON object.")
    return approval


def build_plan(config: dict[str, Any]) -> dict[str, Any]:
    raw = collect(config)
    research_diagnostics = getattr(raw, "diagnostics", {"providers": {}, "errors": [], "empty_queries": []})
    external_evidence = _load_external_source_evidence()
    ranked = rank_items(raw, config)
    accepted = [item for item in ranked if item["accepted"]]
    top = accepted[:8]
    if not top:
        # Retain one HTTPS discovery lead for metadata-only commentary; if all providers are down, use an original evergreen explainer.
        top = [item for item in ranked if str(item.get('url', '')).startswith('https://')][:1]
    if not top:
        top = [{
            "title": "Cách kiểm tra xu hướng video trước khi tin và chia sẻ",
            "url": "https://www.youtube.com/@BQI.P11",
            "source": "BQI biên tập gốc", "language": "vi", "region": "VN",
            "discovery_type": "original_evergreen_fallback",
            "score": 0, "reasons": ["Nguồn xu hướng tạm thời không khả dụng; dùng nội dung evergreen gốc."],
            "accepted": False, "collected_at": datetime.now(timezone.utc).isoformat(),
        }]
    subtitle_checks = 0
    subtitle_provider_blocked = False
    blocked_statuses = {"endpoint_blocked_http_412", "rate_limited", "access_denied"}
    for candidate in top:
        is_bilibili = candidate.get("platform") == "Bilibili" or "bilibili.com/video/" in str(candidate.get("url", ""))
        if not is_bilibili:
            continue
        if subtitle_provider_blocked:
            candidate["public_subtitle_check"] = {
                "status": "skipped_after_provider_block",
                "content_verified": False,
                "notice": "Đã dừng kiểm tra tiếp sau khi API từ chối hoặc giới hạn truy cập.",
            }
            continue
        if subtitle_checks >= 3:
            candidate["public_subtitle_check"] = {"status": "not_checked_limit_reached", "content_verified": False}
            continue
        result = fetch_bilibili_public_subtitles(str(candidate.get("url", "")))
        candidate["public_subtitle_check"] = result
        subtitle_checks += 1
        if result.get("status") in blocked_statuses:
            subtitle_provider_blocked = True
    ideas = []
    for index, original_item in enumerate(top, start=1):
        item = dict(original_item)
        if external_evidence:
            expected_title = str(external_evidence.get("matched_trend_title", "")).strip().casefold()
            expected_url = str(external_evidence.get("matched_trend_url", "")).strip()
            discovered_title = str(item.get("title", "")).strip().casefold()
            discovered_url = str(item.get("url", "")).strip()
            if (expected_title and expected_title == discovered_title) or (expected_url and expected_url == discovered_url):
                item["source_evidence"] = {
                    key: value for key, value in external_evidence.items()
                    if key not in {"matched_trend_title", "matched_trend_url"}
                }
        evidence_ready = _source_evidence_ready(item)
        scripts = {}
        adaptation_error = None
        production_mode = "source_led_verified" if evidence_ready else "original_metadata_commentary"
        if evidence_ready:
            try:
                translated_evidence = translate_source_evidence(item["source_evidence"])
                scripts = build_source_led_scripts(translated_evidence)
                approval_package = _load_editorial_approval()
                if approval_package:
                    scripts = attach_editorial_approval(scripts, approval_package, item["title"])
                elif os.environ.get("BQI_AUTO_APPROVE_EDITORIAL") == "YES":
                    scripts = attach_automated_quality_approval(scripts, translated_evidence, item["title"])
                else:
                    scripts = attach_editorial_approval(scripts, None, item["title"])
            except (SourceAdaptationError, TranslationError) as exc:
                adaptation_error = str(exc)
        if not scripts:
            try:
                scripts = build_original_trend_scripts(item)
                production_mode = str(scripts.get("production_mode") or production_mode)
            except (TypeError, ValueError) as exc:
                adaptation_error = str(exc)
        has_long_draft = bool(scripts.get("long_video", {}).get("sections"))
        has_short_draft = bool(scripts.get("short_video", {}).get("beats"))
        structure_ready = has_long_draft and has_short_draft
        editorially_approved = structure_ready and all(
            (scripts.get(key, {}).get("approval") or {}).get("passed") is True
            for key in ("long_video", "short_video")
        )
        qc = {
            "passed_structure": structure_ready,
            "approved_for_production": editorially_approved,
            "approved_for_publishing": editorially_approved and not production_mode.startswith("original_"),
            "status": (
                "original_metadata_preview_only_not_publishable"
                if editorially_approved and production_mode.startswith("original_") else
                "automated_quality_gate_passed_waiting_assets_and_technical_qc"
                if editorially_approved else
                "draft_needs_human_editorial_review" if structure_ready else
                "blocked_waiting_for_source_led_script_engine"
            ),
            "global_checks": [
                "Đối chiếu nội dung nguồn, phân đoạn, hình ảnh và chủ đề trước khi duyệt biên tập.",
                "Đối chiếu bản dịch, sắc thái, tên riêng và người nói với nội dung gốc.",
                "Dựng thử, đồng bộ giọng đọc-phụ đề và chạy technical QC trước khi xuất bản.",
            ],
        }
        long_angle = (
            f"Bình luận metadata gốc: {len(scripts['long_video']['sections'])} phân đoạn; nội dung nguồn chưa xác minh"
            if has_long_draft and production_mode.startswith("original_") else
            f"Bản nháp từ nguồn đã xác minh: {len(scripts['long_video']['sections'])} phân đoạn"
            if has_long_draft else "Chờ gói BQI_SOURCE_EVIDENCE_JSON hợp lệ"
        )
        short_angle = (
            f"Bản nháp Short từ {len(scripts['short_video']['beats'])} nhịp"
            if has_short_draft else "Chờ nội dung nguồn được xác minh"
        )
        ideas.append({
            "rank": index,
            "trend_title": item["title"],
            "source": item.get("source", ""),
            "source_url": item["url"],
            "source_language": item.get("language", "unknown"),
            "source_region": item.get("region", "unknown"),
            "discovery_type": item.get("discovery_type", "unknown"),
            "public_subtitle_check": {
                key: value for key, value in (item.get("public_subtitle_check") or {}).items()
                if key != "tracks"
            },
            "source_review_draft": build_source_review_draft(
                trend_title=item["title"],
                source_url=item["url"],
                subtitle_check=item.get("public_subtitle_check") or {},
            ),
            "production_mode": production_mode if scripts else "research_only",
            "source_evidence_supplied": evidence_ready,
            "source_content_verified": evidence_ready,
            "source_adaptation_error": adaptation_error,
            "score": item["score"],
            "reasons": item["reasons"],
            "long_video_angle": long_angle,
            "short_video_angle": short_angle,
            "scripts": scripts,
            "quality_control": qc,
            "copyright_confirmation": "Bước xác nhận bản quyền riêng đã tắt; hệ thống không kết luận tình trạng pháp lý của tư liệu.",
        })

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "channel": config["channel_name"],
        "handle": config["channel_handle"],
        "daily_targets": config["daily_targets"],
        "collected_count": len(raw),
        "research_diagnostics": research_diagnostics,
        "accepted_count": len(accepted),
        "source_evidence_count": sum(1 for item in ideas if item["source_evidence_supplied"]),
        "source_led_script_engine_ready": any(bool(idea.get("scripts")) and idea.get("source_content_verified") for idea in ideas),
        "original_fallback_script_ready": any(idea.get("production_mode") == "original_metadata_commentary" for idea in ideas),
        "ideas": ideas,
        "publishing_enabled": bool(config.get("publishing", {}).get("enabled", False)),
        "notice": "Khi thiếu source evidence, agent tạo bản bình luận metadata gốc có nhãn chưa xác minh; không dịch, tải lại hoặc mô phỏng video nguồn. Bản này không đủ điều kiện tự đăng công khai.",
    }


def save_plan(plan: dict[str, Any], produce: bool = True) -> tuple[Path, Path]:
    date_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    output_dir = ROOT / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"plan-{date_key}.json"
    md_path = output_dir / f"plan-{date_key}.md"
    json_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    review_drafts = []
    for idea in plan.get("ideas", []):
        draft = idea.get("source_review_draft") if isinstance(idea, dict) else None
        if not isinstance(draft, dict):
            continue
        rank = int(idea.get("rank", 0) or 0)
        review_path = output_dir / f"source-review-draft-{date_key}-rank-{rank:02d}.json"
        review_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
        review_drafts.append(review_path.name)
    lines = [
        f"# Kế hoạch nội dung BQI – {date_key}", "",
        f"- Kênh: {plan['channel']} ({plan['handle']})",
        f"- Thu thập: {plan['collected_count']} mục | Đạt tiêu chí chủ đề: {plan['accepted_count']}",
        f"- Gói nội dung nguồn đã cung cấp: {plan.get('source_evidence_count', 0)}", "",
        "## Phiếu rà soát nguồn",
        *([f"- {name} (bản nháp chưa xác minh; cần con người rà soát trước khi dùng)." for name in review_drafts] or ["- Chưa có phụ đề công khai đủ điều kiện để tạo phiếu rà soát."]),
        "",
        "## Chẩn đoán nguồn thu thập",
        *[f"- {name}: {stats.get('items', 0)} mục từ {stats.get('queries', 0)} truy vấn" for name, stats in plan.get("research_diagnostics", {}).get("providers", {}).items()],
        *[f"- Lỗi {err.get('provider')} ({err.get('query')}): {err.get('message')}" for err in plan.get("research_diagnostics", {}).get("errors", [])],
        *[f"- Không có kết quả {entry.get('provider')} ({entry.get('query')}): {entry.get('message')}" for entry in plan.get("research_diagnostics", {}).get("empty_queries", [])],
        f"- Mục tiêu: {plan['daily_targets']['long_video']} video dài + {plan['daily_targets']['short_video']} Short", "",
        "> RSS chỉ dùng để phát hiện xu hướng. Không được coi tiêu đề RSS là transcript, bản dịch hoặc bằng chứng video gốc.", "",
    ]
    if not plan["ideas"]:
        lines += ["## Chưa có chủ đề đạt tiêu chí", "", "Kiểm tra RSS hoặc điều chỉnh từ khóa trong config.json."]
    for idea in plan["ideas"]:
        lines += [
            f"## {idea['rank']}. {idea['trend_title']}",
            f"- Nguồn tham khảo: {idea['source']} – {idea['source_url']}",
            f"- Ngôn ngữ/khu vực: {idea['source_language']} / {idea['source_region']}",
            f"- Loại dữ liệu: {idea['discovery_type']}",
            f"- Gói nội dung nguồn: {'Đã nhận' if idea['source_evidence_supplied'] else 'Chưa có'}",
            f"- Phụ đề Bilibili công khai: {(idea.get('public_subtitle_check') or {}).get('status', 'không áp dụng')}",
            f"- Điểm: {idea['score']}",
            f"- Góc video dài: {idea['long_video_angle']}",
            f"- Góc Short: {idea['short_video_angle']}",
            f"- Xác nhận bản quyền: {idea['copyright_confirmation']}", "",
        ]
        if not idea["scripts"]:
            lines += [
                "### Trạng thái biên tập",
                "Chưa viết lời thoại. Cần gói BQI_SOURCE_EVIDENCE_JSON có nội dung nguồn đã xác minh, phương pháp xác minh và tối thiểu 6 phân đoạn.",
                "",
            ]
            continue
        lines += ["### Kịch bản video dài"]
        for section in idea["scripts"]["long_video"]["sections"]:
            lines += [f"**{section['time']} – {section['name']}**", section["narration"], f"_Hình ảnh: {section['visual']}_", ""]
        lines += ["### Kịch bản Short"]
        for beat in idea["scripts"]["short_video"]["beats"]:
            lines += [f"**{beat['time']} – {beat['name']}**", beat["dialogue"], f"_Hình ảnh: {beat['visual']}_", ""]
        lines += ["### Kiểm tra trước sản xuất", *[f"- {x}" for x in idea["quality_control"]["global_checks"]], ""]

    md_path.write_text("\n".join(lines), encoding="utf-8")
    if not produce:
        print("DRY RUN: chỉ nghiên cứu và lập kế hoạch; bỏ qua voice, tải media và render.")
        return json_path, md_path
    prepare_production_package(plan, output_dir)
    # Bind each generated production package to the exact source/script hash so
    # stale WAVs, footage and MP4s from an earlier run cannot pass release audit.
    for planned_idea in plan.get("ideas", []):
        rank = int(planned_idea.get("rank", 0))
        digest = scripts_sha256(planned_idea.get("scripts") or {})
        for fmt in ("long", "short"):
            manifest_path = output_dir / "production" / f"idea-{rank:02d}-{fmt}-manifest.json"
            if manifest_path.is_file():
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["script_sha256"] = digest
                manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    if not plan["ideas"]:
        print("Không có ý tưởng; bỏ qua sản xuất.")
    else:
        top_idea = plan["ideas"][0]
        scripts_approved = bool(top_idea.get("scripts")) and all(
            (top_idea.get("scripts", {}).get(key, {}).get("approval") or {}).get("passed") is True
            for key in ("long_video", "short_video")
        )
        if not scripts_approved:
            print("PRODUCTION BLOCKED: thiếu source evidence hoặc bản dịch do người cung cấp; không tạo lời thoại giả hay MP4.")
        else:
            for video_format in ("long", "short"):
                try:
                    synthesize_plan_item(json_path, 1, video_format)
                except (RuntimeError, ValueError, FileNotFoundError) as exc:
                    print(f"Voice {video_format} chưa tạo được: {exc}")
            # Either supported provider can start automatic footage retrieval; Pexels is the backup when Pixabay is unavailable.
            stock_ready = bool(os.environ.get("PIXABAY_API_KEY") or os.environ.get("PEXELS_API_KEY"))
            for video_format in ("long", "short"):
                stock_complete = False
                if stock_ready:
                    key = "long_video" if video_format == "long" else "short_video"
                    script = top_idea["scripts"][key]
                    scenes = script.get("sections") if video_format == "long" else script.get("beats")
                    stock_folder = output_dir / "production" / f"idea-01-{video_format}"
                    try:
                        manifest = create_stock_footage_package(scenes, stock_folder / "visuals", top_idea["trend_title"])
                        (stock_folder / "visuals-manifest.json").write_text(
                            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
                        )
                        stock_complete = len(scenes) > 0 and manifest.get("downloaded_count") == len(scenes)
                        print(f"Stock footage {video_format}: {manifest['downloaded_count']}/{len(scenes)} clips")
                    except (RuntimeError, ValueError, OSError) as exc:
                        print(f"Stock footage {video_format} chưa sẵn sàng: {exc}")
                if not stock_complete:
                    create_visual_package(json_path, 1, video_format, output_dir)
                    print(f"Footage chưa đủ cảnh cho {video_format}; dùng đồ họa gốc có nhãn minh họa, không giả làm video nguồn.")
            if shutil.which("ffmpeg"):
                for video_format in ("long", "short"):
                    try:
                        if stock_complete:
                            voice = output_dir / "production" / f"idea-01-{video_format}-voice.wav"
                            rendered = render_stock_preview(json_path, 1, video_format, voice)
                        else:
                            rendered = render_preview(json_path, 1, video_format)
                        report = save_video_qc(rendered, video_format)
                        print(f"Technical QC {video_format}: {report['passed_preview_technical_qc']}")
                    except (RuntimeError, ValueError, FileNotFoundError) as exc:
                        print(f"Preview {video_format} chưa kết xuất: {exc}")
            else:
                print("FFmpeg chưa cài; chưa kết xuất MP4.")
    return json_path, md_path


def run_pipeline(config: dict[str, Any], dry_run: bool = False) -> tuple[dict[str, Any], Path, Path]:
    plan = build_plan(config)
    json_path, md_path = save_plan(plan, produce=not dry_run)
    return plan, json_path, md_path
