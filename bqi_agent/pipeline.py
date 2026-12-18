from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import ROOT
from .research import collect
from .scoring import rank_items
from .production import prepare_production_package
from .source_adaptation import build_source_led_scripts, SourceAdaptationError
from .translation import translate_source_evidence, TranslationError
from .editorial_approval import attach_editorial_approval, attach_automated_quality_approval, scripts_sha256
from .source_review import build_source_review_draft
from .source_downloader import download_source_video
from .render_source import render_source_video
from .voice import synthesize_plan_item
from .media_qc import save_video_qc
from .release_selection import select_release_candidate
from .upload_ledger import load_ledger
from .source_dedupe import filter_reusable_source_ideas


def _source_evidence_ready(item: dict[str, Any]) -> bool:
    """Require two distinct, content-verified and authorized source packages."""
    evidence = item.get("source_evidence")
    if not isinstance(evidence, dict):
        return False
    long_source = evidence.get("long_video_source")
    short_source = evidence.get("short_video_source")
    if not isinstance(long_source, dict) or not isinstance(short_source, dict):
        return False

    def valid(source: dict[str, Any]) -> bool:
        source_url = str(source.get("source_url", "")).strip()
        platform = str(source.get("platform", "")).strip().casefold()
        try:
            parsed = urllib.parse.urlsplit(source_url)
            safe_base = (parsed.scheme.lower() == "https" and parsed.username is None
                         and parsed.password is None and parsed.port is None and not parsed.fragment)
            host = (parsed.hostname or "").lower()
        except ValueError:
            return False
        safe_url = (
            platform == "douyin" and safe_base
            and host in {"douyin.com", "www.douyin.com", "v.douyin.com"}
        )
        segments = source.get("segments")
        return bool(
            safe_url and source.get("content_verified") is True
            and bool(str(source.get("verification_method", "")).strip())
            and source.get("download_authorized") is True
            and len(str(source.get("download_authorization_basis", "")).strip()) >= 8
            and 10 <= len(str(source.get("working_title_vi", "")).strip()) <= 90
            and bool(re.fullmatch(r"\d{8,30}", str(source.get("source_video_id", "")).strip()))
            and bool(re.fullmatch(r"[a-fA-F0-9]{64}", str(source.get("source_sha256", "")).strip()))
            and source.get("human_visual_reviewed") is True
            and isinstance(segments, list) and len(segments) >= 6
            and all(isinstance(segment, dict) and all(bool(str(segment.get(field, "")).strip())
                for field in ("source_text", "vietnamese_translation", "visual_description", "speaker")) for segment in segments)
            and isinstance(source.get("translation_metadata"), dict)
            and source["translation_metadata"].get("status") in {"human_supplied", "human_reviewed"}
        )

    long_url = str(long_source.get("source_url", "")).strip().rstrip("/")
    short_url = str(short_source.get("source_url", "")).strip().rstrip("/")
    long_media = str(long_source.get("media_download_url", "")).strip().rstrip("/")
    short_media = str(short_source.get("media_download_url", "")).strip().rstrip("/")
    distinct_media = not (long_media and short_media and long_media.casefold() == short_media.casefold())
    distinct_ids = str(long_source.get("source_video_id", "")).strip() != str(short_source.get("source_video_id", "")).strip()
    distinct_hashes = str(long_source.get("source_sha256", "")).casefold() != str(short_source.get("source_sha256", "")).casefold()
    return bool(long_url and short_url and long_url.casefold() != short_url.casefold()
                and distinct_ids and distinct_hashes and distinct_media
                and valid(long_source) and valid(short_source))


def _validate_downloaded_source(source_meta: dict[str, Any], source_evidence: dict[str, Any]) -> None:
    """Fail closed if the downloaded asset does not match the reviewed Douyin source identity."""
    if str(source_meta.get("platform") or "").strip().casefold() != "douyin":
        raise RuntimeError("Downloaded media provider does not match Douyin-only source policy.")
    expected_url = str(source_evidence.get("source_url") or "").strip().rstrip("/").casefold()
    actual_url = str(source_meta.get("source_url") or "").strip().rstrip("/").casefold()
    if not expected_url or actual_url != expected_url:
        raise RuntimeError("Downloaded Douyin source URL does not match the reviewed source evidence.")
    expected_id = str(source_evidence.get("source_video_id") or "").strip()
    actual_id = str(source_meta.get("video_id") or "").strip()
    if not expected_id or actual_id != expected_id:
        raise RuntimeError(
            f"Downloaded Douyin video ID mismatch: expected {expected_id or 'missing'}, "
            f"received {actual_id or 'missing'}."
        )
    expected_hash = str(source_evidence.get("source_sha256") or "").strip().casefold()
    actual_hash = str(source_meta.get("sha256") or "").strip().casefold()
    if not re.fullmatch(r"[a-f0-9]{64}", expected_hash) or actual_hash != expected_hash:
        raise RuntimeError("Downloaded MP4 SHA-256 does not match the reviewed source evidence.")
    try:
        expected_size = int(source_evidence.get("source_size_bytes") or 0)
        recorded_size = int(source_meta.get("file_size_bytes") or 0)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("Downloaded media size metadata is invalid.") from exc
    source_path = Path(str(source_meta.get("local_path") or ""))
    if not source_path.is_file() or source_path.stat().st_size <= 0:
        raise RuntimeError("Downloaded Douyin source file is missing or empty.")
    actual_size = source_path.stat().st_size
    if recorded_size != actual_size:
        raise RuntimeError("Downloaded media size metadata does not match the actual file.")
    if expected_size > 0 and actual_size != expected_size:
        raise RuntimeError("Downloaded MP4 size does not match the reviewed source evidence.")
    actual_digest = hashlib.sha256()
    with source_path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            actual_digest.update(chunk)
    if actual_digest.hexdigest() != expected_hash:
        raise RuntimeError("Actual downloaded MP4 SHA-256 does not match the reviewed source evidence.")
    if source_meta.get("production_use_approved") is not True:
        raise RuntimeError("Downloaded source lacks explicit production-use approval.")


def _load_external_source_evidence() -> list[dict[str, Any]] | None:
    """Load one or more independently verified source packages; malformed input blocks production."""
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
            if isinstance(evidence, str):
                evidence = json.loads(evidence)
        except json.JSONDecodeError as exc:
            print(f"SOURCE EVIDENCE WARNING: {label} is invalid JSON at line {exc.lineno}, column {exc.colno}; trying fallback.")
            continue
        if isinstance(evidence, dict):
            return [evidence]
        if isinstance(evidence, list) and evidence and all(isinstance(item, dict) for item in evidence):
            return evidence
        print(f"SOURCE EVIDENCE WARNING: {label} must contain an object or a non-empty array of objects; trying fallback.")
    print("SOURCE EVIDENCE UNAVAILABLE: production is blocked; no synthetic script, illustration video, or substitute content will be generated.")
    return None


def _load_editorial_approval() -> dict[str, Any] | None:
    secret_payload = os.environ.get("BQI_EDITORIAL_APPROVAL_JSON", "").strip()
    if secret_payload:
        try:
            approval = json.loads(secret_payload)
            if isinstance(approval, str):
                approval = json.loads(approval)
        except json.JSONDecodeError as exc:
            raise ValueError("BQI_EDITORIAL_APPROVAL_JSON không phải JSON hợp lệ (kể cả lớp JSON lồng).") from exc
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
    # Keep external discovery records as trend leads; never treat their URLs as
    # production footage. Only validated Douyin URLs in source_evidence can be downloaded.
    for candidate in top:
        try:
            parsed_candidate = urllib.parse.urlsplit(str(candidate.get("url", "")))
            candidate_host = (parsed_candidate.hostname or "").lower()
            candidate["source_url_eligible"] = (
                str(candidate.get("platform", "")).strip().casefold() == "douyin"
                and parsed_candidate.scheme.lower() == "https"
                and candidate_host in {"douyin.com", "www.douyin.com", "v.douyin.com"}
                and parsed_candidate.username is None
                and parsed_candidate.password is None
                and parsed_candidate.port is None
                and not parsed_candidate.fragment
            )
        except ValueError:
            candidate["source_url_eligible"] = False
        candidate["public_subtitle_check"] = {"status": "not_used_for_external_trend_sources", "content_verified": False,
            "notice": "Nguồn khám phá bên ngoài chỉ là tín hiệu trend; URL tải footage phải nằm trong source evidence và qua bộ xác minh theo nhà cung cấp."}

    # A complete owner-supplied source pair is a valid production input even when
    # trend discovery did not independently rediscover those exact Douyin posts.
    # Keep it explicitly labelled as supplied-source intake, never as a trend hit.
    for package in external_evidence or []:
        if not isinstance(package, dict) or not _source_evidence_ready({"source_evidence": package}):
            continue
        package_title = str(package.get("matched_trend_title") or "").strip()
        package_url = str(package.get("matched_trend_url") or "").strip()
        already_matched = any(
            (package_title and str(candidate.get("title", "")).strip().casefold() == package_title.casefold())
            or (package_url and str(candidate.get("url", "")).strip() == package_url)
            for candidate in top
        )
        if already_matched:
            continue
        long_source = package["long_video_source"]
        supplied_title = package_title or str(long_source.get("working_title_vi") or "").strip()
        supplied_url = package_url or str(long_source.get("source_url") or "").strip()
        if not supplied_title or not supplied_url:
            continue
        top.append({
            "title": supplied_title,
            "url": supplied_url,
            "source": "BQI owner-supplied source pair",
            "language": "zh-CN",
            "region": "CN",
            "platform": str(long_source.get("platform") or "Douyin"),
            "discovery_type": "owner_supplied_source",
            "score": 0,
            "reasons": ["Nguồn footage do chủ kênh cung cấp; không được tính là phát hiện xu hướng."],
            "public_subtitle_check": {
                "status": "not_used_for_external_trend_sources",
                "content_verified": False,
                "notice": "Nội dung được lấy từ gói source evidence do chủ kênh cung cấp, không phải kết quả khám phá xu hướng.",
            },
        })

    ideas = []
    evidence_packages = [external_evidence] if isinstance(external_evidence, dict) else (external_evidence or [])
    for index, original_item in enumerate(top, start=1):
        item = dict(original_item)
        if evidence_packages:
            discovered_title = str(item.get("title", "")).strip().casefold()
            discovered_url = str(item.get("url", "")).strip()
            matched_evidence = next((
                package for package in evidence_packages
                if (
                    str(package.get("matched_trend_title", "")).strip().casefold()
                    and str(package.get("matched_trend_title", "")).strip().casefold() == discovered_title
                ) or (
                    str(package.get("matched_trend_url", "")).strip()
                    and str(package.get("matched_trend_url", "")).strip() == discovered_url
                ) or (
                    not str(package.get("matched_trend_title", "")).strip()
                    and not str(package.get("matched_trend_url", "")).strip()
                    and item.get("discovery_type") == "owner_supplied_source"
                    and str((package.get("long_video_source") or {}).get("source_url", "")).strip() == discovered_url
                )
            ), None)
            if matched_evidence is not None:
                item["source_evidence"] = {
                    key: value for key, value in matched_evidence.items()
                    if key not in {"matched_trend_title", "matched_trend_url"}
                }
        evidence_ready = _source_evidence_ready(item)
        scripts = {}
        adaptation_error = None
        production_mode = "source_led_verified" if evidence_ready else "blocked_waiting_for_real_source_media"
        if evidence_ready:
            try:
                pair = item["source_evidence"]
                long_evidence = translate_source_evidence(pair["long_video_source"])
                short_evidence = translate_source_evidence(pair["short_video_source"])
                long_scripts = build_source_led_scripts(long_evidence)
                short_scripts = build_source_led_scripts(short_evidence)
                scripts = {
                    "source_evidence": {"long_video_source": long_evidence, "short_video_source": short_evidence},
                    "source_metadata": {
                        "long_video": long_scripts.get("source_metadata", {}),
                        "short_video": short_scripts.get("source_metadata", {}),
                        "translation_metadata": {
                            "status": "human_supplied" if all(
                                (x.get("translation_metadata") or {}).get("status") in {"human_supplied", "human_reviewed"}
                                for x in (long_evidence, short_evidence)
                            ) else "machine_translated_pending_human_review"
                        },
                    },
                    "long_video": long_scripts["long_video"],
                    "short_video": short_scripts["short_video"],
                }
                approval_package = _load_editorial_approval()
                if approval_package:
                    scripts = attach_editorial_approval(scripts, approval_package, item["title"])
                else:
                    scripts = attach_automated_quality_approval(scripts, pair, item["title"])
            except (SourceAdaptationError, TranslationError) as exc:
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
            "approved_for_publishing": False,
            "status": (
                "blocked_waiting_for_real_source_media_and_verified_content"
                if not evidence_ready else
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
            f"Bản nháp từ nguồn đã xác minh: {len(scripts['long_video']['sections'])} phân đoạn"
            if has_long_draft else "Chờ video nguồn tải về và nội dung được xác minh"
        )
        short_angle = (
            f"Bản nháp Short từ {len(scripts['short_video']['beats'])} nhịp"
            if has_short_draft else "Chờ nội dung nguồn được xác minh"
        )
        # Expose the canonical, approval-independent digest in the review plan.
        # This lets a reviewer create the exact per-run approval package without
        # guessing which serialization or fields are covered by the hash.
        script_digest = scripts_sha256(scripts) if scripts else ""
        ideas.append({
            "rank": index,
            "trend_title": item["title"],
            "script_sha256": script_digest,
            "source": item.get("source", ""),
            "source_url": item["url"],
            "source_url_eligible": bool(item.get("source_url_eligible", False)),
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
                platform=item.get("platform") or item.get("source") or "External discovery",
            ),
            "production_mode": production_mode,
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
        "ideas": ideas,
        "publishing_enabled": bool(config.get("publishing", {}).get("enabled", False)),
        "notice": "Chỉ sản xuất khi có video nguồn thực tế được tải về, nội dung được xác minh và footage đủ cảnh. Khi thiếu nguồn hoặc nhà cung cấp lỗi, giữ trạng thái BLOCKED; tuyệt đối không tự dựng video thay thế bằng thẻ minh họa.",
    }


def save_plan(plan: dict[str, Any], produce: bool = True) -> tuple[Path, Path]:
    date_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    output_dir = ROOT / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"plan-{date_key}.json"
    md_path = output_dir / f"plan-{date_key}.md"
    ledger_path = Path(os.environ.get("BQI_UPLOAD_LEDGER_PATH", output_dir / "upload-ledger.json"))
    ledger_error = ""
    try:
        upload_ledger = load_ledger(ledger_path)
        production_ideas, dedupe_stats = filter_reusable_source_ideas(plan.get("ideas", []), upload_ledger)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        production_ideas = []
        dedupe_stats = {"excluded_completed": 0, "excluded_uncertain": 0}
        ledger_error = f"{type(exc).__name__}: {exc}"
    plan["production_source_dedupe"] = {
        **dedupe_stats,
        "eligible_candidates": len(production_ideas),
        "ledger_path": str(ledger_path),
        "status": "blocked_invalid_ledger" if ledger_error else "checked",
        "error": ledger_error,
    }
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
            f"- Kiểm tra phụ đề tự động: {(idea.get('public_subtitle_check') or {}).get('status', 'không áp dụng')}",
            f"- Điểm: {idea['score']}",
            f"- Góc video dài: {idea['long_video_angle']}",
            f"- Góc Short: {idea['short_video_angle']}",
            f"- SHA-256 kịch bản (dùng cho gói duyệt theo lần chạy): {idea.get('script_sha256') or 'Chưa có kịch bản nguồn hợp lệ'}",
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
    selected_idea = select_release_candidate(production_ideas)
    production_plan = {**plan, "ideas": [selected_idea] if selected_idea is not None else []}
    if production_plan["ideas"]:
        prepare_production_package(production_plan, output_dir)
    # Bind each generated production package to the exact source/script hash so
    # stale WAVs, footage and MP4s from an earlier run cannot pass release audit.
    for planned_idea in production_plan.get("ideas", []):
        rank = int(planned_idea.get("rank", 0))
        digest = scripts_sha256(planned_idea.get("scripts") or {})
        for fmt in ("long", "short"):
            manifest_path = output_dir / "production" / f"idea-{rank:02d}-{fmt}-manifest.json"
            if manifest_path.is_file():
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["script_sha256"] = digest
                manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    if not production_plan["ideas"]:
        print("PRODUCTION BLOCKED: chưa có video nguồn thực tế và nội dung đã xác minh; không tạo video thay thế.")
    else:
        top_idea = production_plan["ideas"][0]
        evidence = top_idea.get("scripts", {}).get("source_evidence") or {}
        long_evidence = evidence.get("long_video_source") if isinstance(evidence, dict) else None
        short_evidence = evidence.get("short_video_source") if isinstance(evidence, dict) else None
        if not isinstance(long_evidence, dict) or not isinstance(short_evidence, dict):
            raise RuntimeError("Thiếu hai gói nguồn độc lập đã được xác minh.")
        long_url = str(long_evidence.get("source_url", "")).strip().rstrip("/")
        short_url = str(short_evidence.get("source_url", "")).strip().rstrip("/")
        if not long_url or not short_url or long_url.casefold() == short_url.casefold():
            raise RuntimeError("Video dài và Short bắt buộc dùng hai URL nguồn khác nhau.")

        from .worker_pool import Task, execute_task_graph
        from . import control_tower
        rank = int(top_idea["rank"])
        worker_context: dict[str, dict[str, Any]] = {"long": {}, "short": {}}
        tasks = []
        for video_format, source_evidence in (("long", long_evidence), ("short", short_evidence)):
            workspace = output_dir / "production" / f"idea-{rank:02d}" / video_format
            subtitle = output_dir / "production" / f"idea-{rank:02d}-{video_format}.srt"
            target = workspace / f"preview-{video_format}.mp4"
            context = worker_context[video_format]

            def download_stage(fmt=video_format, evidence=source_evidence, work=workspace, state=context):
                source_meta = download_source_video(evidence, work / "source")
                _validate_downloaded_source(source_meta, evidence)
                state["source_meta"] = source_meta
                print(f"Douyin source identity and SHA-256 verified for {fmt}: {source_meta['local_path']} ({source_meta['file_size_bytes']} bytes)")
                return source_meta

            def voice_stage(fmt=video_format, state=context):
                voice_path = synthesize_plan_item(json_path, rank, fmt)
                state["voice_path"] = voice_path
                return voice_path

            def render_stage(fmt=video_format, state=context, sub=subtitle, out=target):
                source_meta = state["source_meta"]
                rendered = render_source_video(source_meta["local_path"], state["voice_path"], sub, out, fmt)
                state["rendered"] = rendered
                return rendered

            def qc_manifest_stage(fmt=video_format, evidence=source_evidence, state=context, sub=subtitle):
                rendered = state["rendered"]
                report = save_video_qc(rendered, fmt)
                manifest_path = output_dir / "production" / f"idea-{rank:02d}-{fmt}-manifest.json"
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest.update({
                    "source_video_metadata": state["source_meta"],
                    "source_url": evidence.get("source_url"),
                    "source_platform": state["source_meta"]["platform"],
                    "render_status": "original_source_video_edited_with_vietnamese_voice",
                    "preview_file": str(rendered),
                    "audio_included": True,
                    "subtitle_sidecar": str(sub),
                    "subtitle_size_bytes": sub.stat().st_size,
                    "subtitle_sha256": hashlib.sha256(sub.read_bytes()).hexdigest(),
                    "voice_file": str(state["voice_path"]),
                    "voice_size_bytes": Path(state["voice_path"]).stat().st_size,
                    "voice_sha256": hashlib.sha256(Path(state["voice_path"]).read_bytes()).hexdigest(),
                    "publishing_status": "pending_release_audit",
                    "render_style": "original_source_video + Vietnamese voice-over + embedded subtitles",
                    "source_subtitle_cleanup": (
                        {"mode": "manual_delogo_mask", "normalized_region": os.environ.get("BQI_SOURCE_SUBTITLE_REGION", "").strip(),
                         "note": "Vùng phụ đề được làm mờ nội suy theo tọa độ do người vận hành cung cấp; cần kiểm tra hình ảnh thủ công."}
                        if os.environ.get("BQI_SOURCE_SUBTITLE_REGION", "").strip() else
                        {"mode": "not_configured", "note": "Phụ đề cháy sẵn trong hình có thể vẫn còn; technical QC không tự phát hiện OCR."}
                    ),
                })
                manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"Source video technical QC {fmt}: {report['passed_preview_technical_qc']}")
                return {"format": fmt, "status": "completed", "preview_file": str(rendered)}

            tasks.extend([
                Task(task_id=f"{video_format}_download", run=download_stage, max_retries=0),
                Task(task_id=f"{video_format}_voice", run=voice_stage, max_retries=0),
                Task(task_id=f"{video_format}_render", run=render_stage, depends_on=(f"{video_format}_download", f"{video_format}_voice"), max_retries=0),
                Task(task_id=f"{video_format}_qc_manifest", run=qc_manifest_stage, depends_on=(f"{video_format}_render",), max_retries=0),
            ])
        execution = execute_task_graph(tasks, max_workers=4, on_update=control_tower._report_worker)
        print(f"PARALLEL WORKER EXECUTION: {execution.status}; " +
              ", ".join(f"{key}={record.status}" for key, record in execution.tasks.items()))
        for video_format in ("long", "short"):
            failed = [
                (task_id, record) for task_id, record in execution.tasks.items()
                if task_id.startswith(f"{video_format}_") and record.status != "succeeded"
            ]
            if failed:
                task_id, record = failed[0]
                reason = record.error or record.status
                print(f"PRODUCTION BLOCKED ({video_format}, {task_id}): {reason}")
                manifest_path = output_dir / "production" / f"idea-{rank:02d}-{video_format}-manifest.json"
                if manifest_path.is_file():
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                    manifest["production_worker_status"] = "blocked"
                    manifest["production_worker_error"] = f"{task_id}: {reason}"
                    manifest["render_status"] = "blocked_source_download_or_edit"
                    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return json_path, md_path


def run_pipeline(config: dict[str, Any], dry_run: bool = False) -> tuple[dict[str, Any], Path, Path]:
    plan = build_plan(config)
    json_path, md_path = save_plan(plan, produce=not dry_run)
    return plan, json_path, md_path
