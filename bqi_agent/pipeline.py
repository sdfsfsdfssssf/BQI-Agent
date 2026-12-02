from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import ROOT
from .qc import quality_report
from .research import collect
from .scoring import rank_items
from .scripts import make_scripts
from .production import prepare_production_package
from .visuals import create_visual_package
from .render import render_preview
from .media_qc import save_video_qc
from .voice import synthesize_plan_item
from .editorial import auto_review_scripts
import os
import shutil


def build_plan(config: dict[str, Any]) -> dict[str, Any]:
    raw = collect(config)
    ranked = rank_items(raw, config)
    accepted = [item for item in ranked if item["accepted"]]
    top = accepted[:8]
    ideas = []
    for index, item in enumerate(top, start=1):
        scripts = make_scripts(item)
        auto_review_scripts(scripts, config)
        qc = quality_report(scripts)
        ideas.append({
            "rank": index,
            "trend_title": item["title"],
            "source": item.get("source", ""),
            "source_url": item["url"],
            "score": item["score"],
            "reasons": item["reasons"],
            "long_video_angle": scripts["long_video"]["working_title"],
            "short_video_angle": scripts["short_video"]["working_title"],
            "scripts": scripts,
            "quality_control": qc,
            "rights_check": "Chưa xác minh quyền sử dụng tư liệu; chỉ dùng làm gợi ý nghiên cứu.",
        })

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "channel": config["channel_name"],
        "handle": config["channel_handle"],
        "daily_targets": config["daily_targets"],
        "collected_count": len(raw),
        "accepted_count": len(accepted),
        "ideas": ideas,
        "publishing_enabled": bool(config.get("publishing", {}).get("enabled", False)),
        "notice": "Đây là bản nháp nghiên cứu và kịch bản; chưa phải video đã sản xuất hoặc đã đăng.",
    }


def save_plan(plan: dict[str, Any]) -> tuple[Path, Path]:
    date_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    output_dir = ROOT / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"plan-{date_key}.json"
    md_path = output_dir / f"plan-{date_key}.md"
    json_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        f"# Kế hoạch nội dung BQI – {date_key}",
        "",
        f"- Kênh: {plan['channel']} ({plan['handle']})",
        f"- Thu thập: {plan['collected_count']} mục | Đạt tiêu chí: {plan['accepted_count']}",
        f"- Mục tiêu: {plan['daily_targets']['long_video']} video dài + {plan['daily_targets']['short_video']} Short",
        "",
        "> Kịch bản đang ở trạng thái nháp. Mọi tư liệu phải được xác minh quyền sử dụng trước khi sản xuất.",
        "",
    ]
    if not plan["ideas"]:
        lines += ["## Chưa có chủ đề đạt tiêu chí", "", "Kiểm tra RSS hoặc điều chỉnh từ khóa trong config.json."]
    for idea in plan["ideas"]:
        lines += [
            f"## {idea['rank']}. {idea['trend_title']}",
            f"- Nguồn tham khảo: {idea['source']} – {idea['source_url']}",
            f"- Điểm: {idea['score']}",
            f"- Góc video dài: {idea['long_video_angle']}",
            f"- Góc Short: {idea['short_video_angle']}",
            f"- QC cấu trúc: {'Đạt' if idea['quality_control']['passed_structure'] else 'Cần sửa'}",
            f"- Bản quyền: {idea['rights_check']}",
            "",
            "### Kịch bản video dài",
        ]
        for section in idea["scripts"]["long_video"]["sections"]:
            lines += [f"**{section['time']} – {section['name']}**", section["narration"], f"_Hình ảnh: {section['visual']}_", ""]
        lines += ["### Kịch bản Short"]
        for beat in idea["scripts"]["short_video"]["beats"]:
            lines += [f"**{beat['time']} – {beat['name']}**", beat["dialogue"], f"_Hình ảnh: {beat['visual']}_", ""]
        lines += ["### Kiểm tra trước sản xuất", *[f"- {x}" for x in idea["quality_control"]["global_checks"]], ""]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    prepare_production_package(plan, output_dir)
    # Generate real voice tracks only when a licensed local model and Piper CLI are available.
    if plan["ideas"] and os.environ.get("PIPER_MODEL_PATH") and shutil.which("piper"):
        for video_format in ("long", "short"):
            try:
                synthesize_plan_item(json_path, 1, video_format)
            except (RuntimeError, ValueError, FileNotFoundError) as exc:
                print(f"Voice {video_format} chưa tạo được: {exc}")
    # Daily target is one long video plus one Short: create original preview cards for the top idea.
    if plan["ideas"]:
        create_visual_package(json_path, 1, "long", output_dir)
        create_visual_package(json_path, 1, "short", output_dir)
        if shutil.which("ffmpeg"):
            for video_format in ("long", "short"):
                try:
                    rendered = render_preview(json_path, 1, video_format)
                    report = save_video_qc(rendered, video_format)
                    print(f"Technical QC {video_format}: {report['passed_preview_technical_qc']}")
                except (RuntimeError, ValueError, FileNotFoundError) as exc:
                    print(f"Preview {video_format} chưa kết xuất: {exc}")
        else:
            print("FFmpeg chưa cài; đã tạo scene cards nhưng chưa kết xuất MP4 preview.")
    return json_path, md_path


def run_pipeline(config: dict[str, Any]) -> tuple[dict[str, Any], Path, Path]:
    plan = build_plan(config)
    json_path, md_path = save_plan(plan)
    return plan, json_path, md_path
