from __future__ import annotations

import argparse
import json
from pathlib import Path


def verify_plan(plan_path: str | Path) -> list[str]:
    plan_file = Path(plan_path)
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    ideas = plan.get("ideas") or []
    if not ideas:
        raise RuntimeError("Không có ý tưởng đủ điều kiện; không thể tạo đủ video hằng ngày.")

    idea = ideas[0]
    rank = int(idea["rank"])
    errors: list[str] = []
    production = plan_file.parent / "production"

    for fmt in ("long", "short"):
        stem = f"idea-{rank:02d}-{fmt}"
        video = production / stem / f"preview-{fmt}.mp4"
        voice = production / f"{stem}-voice.wav"
        manifest_path = production / f"{stem}-manifest.json"
        qc_path = video.with_suffix(".qc.json")

        for required in (video, voice, manifest_path, qc_path):
            if not required.is_file() or required.stat().st_size == 0:
                errors.append(f"{fmt}: thiếu hoặc rỗng {required}")
        if errors and any(not p.is_file() for p in (video, voice, manifest_path, qc_path)):
            continue

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        qc = json.loads(qc_path.read_text(encoding="utf-8"))
        if manifest.get("audio_included") is not True:
            errors.append(f"{fmt}: manifest không xác nhận đã ghép giọng đọc.")
        if qc.get("passed_preview_technical_qc") is not True:
            errors.append(f"{fmt}: technical QC không đạt: {qc.get('checks')}")
        if qc.get("has_audio") is not True:
            errors.append(f"{fmt}: video không có âm thanh hợp lệ.")
        if qc.get("has_embedded_subtitles") is not True:
            errors.append(f"{fmt}: video không có phụ đề nhúng.")

    if errors:
        raise RuntimeError("\n".join(errors))
    return [str(production / f"idea-{rank:02d}-{fmt}" / f"preview-{fmt}.mp4") for fmt in ("long", "short")]


def main() -> int:
    parser = argparse.ArgumentParser(description="Strict daily output verification")
    parser.add_argument("--plan", help="Path to generated plan JSON")
    args = parser.parse_args()
    if args.plan:
        plan_path = Path(args.plan)
    else:
        plans = sorted(Path("output").glob("plan-*.json"))
        if not plans:
            raise SystemExit("Không tìm thấy output/plan-*.json")
        plan_path = plans[-1]
    outputs = verify_plan(plan_path)
    print("Daily deliverables verified:")
    for path in outputs:
        print(f" - {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
