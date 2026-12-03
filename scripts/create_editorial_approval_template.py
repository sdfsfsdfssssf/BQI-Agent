from __future__ import annotations

import argparse
import json
from pathlib import Path

from bqi_agent.editorial_approval import scripts_sha256


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a review template bound to exact BQI scripts")
    parser.add_argument("--plan", required=True, help="Path to output/plan-YYYY-MM-DD.json")
    parser.add_argument("--rank", type=int, default=1)
    parser.add_argument("--output", default="output/editorial-approval-template.json")
    args = parser.parse_args()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    idea = next((item for item in plan.get("ideas", []) if int(item.get("rank", -1)) == args.rank), None)
    if not idea or not idea.get("scripts", {}).get("long_video") or not idea.get("scripts", {}).get("short_video"):
        raise SystemExit("Không tìm thấy đủ hai bản nháp long/short cho rank đã chọn.")
    scripts = idea["scripts"]
    template = {
        "decision": "pending_review",
        "reviewer": "",
        "approved_at": "",
        "matched_trend_title": idea.get("trend_title", ""),
        "script_sha256": scripts_sha256(scripts),
        "approved_formats": [],
        "instruction": "Chỉ đổi decision thành approved sau khi đã đối chiếu nguồn, bản dịch, lời thoại và cả hai định dạng. Hash sẽ mất hiệu lực nếu nội dung kịch bản thay đổi."
    }
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Review template created: {destination}")
    print(f"Trend: {template['matched_trend_title']}")
    print(f"Script SHA-256: {template['script_sha256']}")
    print("Template is NOT an approval; fill it only after editorial review.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
