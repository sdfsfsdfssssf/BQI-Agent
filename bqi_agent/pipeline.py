from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import ROOT
from .research import collect
from .scoring import rank_items


def build_plan(config: dict[str, Any]) -> dict[str, Any]:
    raw = collect(config)
    ranked = rank_items(raw, config)
    accepted = [item for item in ranked if item["accepted"]]
    top = accepted[:8]
    ideas = []
    for index, item in enumerate(top, start=1):
        ideas.append({
            "rank": index,
            "trend_title": item["title"],
            "source": item.get("source", ""),
            "source_url": item["url"],
            "score": item["score"],
            "reasons": item["reasons"],
            "long_video_angle": (
                f"Phân tích câu chuyện '{item['title']}' theo cấu trúc mở đầu gây tò mò, "
                "diễn biến có bối cảnh rõ ràng, 3 điểm đáng chú ý và kết luận riêng."
            ),
            "short_video_angle": (
                f"Một tình huống 30–45 giây lấy cảm hứng từ chủ đề '{item['title']}', "
                "có hook trong 2 giây đầu và phần kết bất ngờ."
            ),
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
        "notice": "Đây là kế hoạch nghiên cứu, chưa phải video đã sản xuất hoặc đã đăng.",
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
        "> Chỉ là kế hoạch nghiên cứu. Mọi tư liệu phải được xác minh quyền sử dụng trước khi sản xuất.",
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
            f"- Bản quyền: {idea['rights_check']}",
            "",
        ]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, md_path


def run_pipeline(config: dict[str, Any]) -> tuple[dict[str, Any], Path, Path]:
    plan = build_plan(config)
    json_path, md_path = save_plan(plan)
    return plan, json_path, md_path
