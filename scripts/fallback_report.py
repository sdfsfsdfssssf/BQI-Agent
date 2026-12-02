from __future__ import annotations

"""Offline emergency content-plan generator.

This deliberately uses only Python's standard library. It is a fallback report,
not a substitute for trend research, voice synthesis, rendering, QC or publishing.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    config_path = ROOT / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    output = ROOT / "output"
    output.mkdir(parents=True, exist_ok=True)
    recovery = ROOT / "recovery"
    recovery.mkdir(parents=True, exist_ok=True)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "offline_fallback",
        "channel": config.get("channel_name", "CHUYỆN SAU 0 GIỜ"),
        "handle": config.get("channel_handle", ""),
        "daily_targets": config.get("daily_targets", {}),
        "allowed_topics": config.get("allowed_topics", []),
        "excluded_topics": config.get("excluded_topics", []),
        "ideas": [],
        "publishing_enabled": False,
        "status": "fallback_only_no_live_research_no_video_no_upload",
        "notice": (
            "Báo cáo dự phòng ngoại tuyến. Không có dữ liệu xu hướng trực tiếp, "
            "không tạo video và không đăng tải."
        ),
    }
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    json_path = output / f"fallback-{stamp}.json"
    md_path = recovery / f"fallback-{stamp}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# BQI Agent – báo cáo dự phòng",
        "",
        f"- Kênh: {report['channel']} ({report['handle']})",
        f"- Thời điểm UTC: {report['generated_at']}",
        "- Chế độ: offline fallback",
        "- Xuất bản: TẮT",
        "",
        "## Chủ đề được phép",
        *[f"- {item}" for item in report["allowed_topics"]],
        "",
        "## Chủ đề loại trừ",
        *[f"- {item}" for item in report["excluded_topics"]],
        "",
        "## Giới hạn",
        "- Không có nghiên cứu xu hướng trực tiếp trong chế độ dự phòng.",
        "- Không tạo kịch bản/video/giọng đọc trong chế độ dự phòng.",
        "- Không tự đăng hoặc tái sử dụng nội dung của bên thứ ba.",
        "- Cần xem log của workflow chính để sửa nguyên nhân gốc.",
    ]
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Fallback JSON: {json_path}")
    print(f"Fallback report: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
