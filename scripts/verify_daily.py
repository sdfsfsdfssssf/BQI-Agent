from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _read_json(path: Path, label: str, errors: list[str]) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        errors.append(f"{label}: không đọc được JSON {path}: {exc}")
        return None
    if not isinstance(value, dict):
        errors.append(f"{label}: JSON không phải object: {path}")
        return None
    return value


def verify_plan(plan_path: str | Path) -> list[str]:
    plan_file = Path(plan_path)
    plan = _read_json(plan_file, "plan", [])
    if plan is None:
        raise RuntimeError(f"Không đọc được kế hoạch: {plan_file}")
    ideas = plan.get("ideas") or []
    if not ideas:
        raise RuntimeError("Không có ý tưởng đủ điều kiện; không thể tạo đủ video hằng ngày.")

    idea = ideas[0]
    rank = int(idea["rank"])
    scripts = idea.get("scripts") or {}
    approvals = [
        (scripts.get(key) or {}).get("approval") or {}
        for key in ("long_video", "short_video")
    ]
    if not all(item.get("passed") is True for item in approvals):
        print(
            "Daily production blocked safely: source-led editorial approval is missing. "
            "No video deliverable is claimed; see the plan and release audit."
        )
        return []
    errors: list[str] = []
    production = plan_file.parent / "production"

    for fmt in ("long", "short"):
        stem = f"idea-{rank:02d}-{fmt}"
        video = production / stem / f"preview-{fmt}.mp4"
        voice = production / f"{stem}-voice.wav"
        manifest_path = production / f"{stem}-manifest.json"
        qc_path = video.with_suffix(".qc.json")
        required = (video, voice, manifest_path, qc_path)
        missing = False
        for path in required:
            if not path.is_file() or path.stat().st_size == 0:
                errors.append(f"{fmt}: thiếu hoặc rỗng {path}")
                missing = True
        if missing:
            continue

        manifest = _read_json(manifest_path, fmt + " manifest", errors)
        qc = _read_json(qc_path, fmt + " QC", errors)
        if manifest is None or qc is None:
            continue

        checks = qc.get("checks") or {}
        if manifest.get("audio_included") is not True:
            errors.append(f"{fmt}: manifest không xác nhận đã ghép giọng đọc.")
        if qc.get("passed_preview_technical_qc") is not True:
            errors.append(f"{fmt}: technical QC không đạt: {checks}")
        if checks.get("has_audio") is not True:
            errors.append(f"{fmt}: video không có âm thanh hợp lệ.")
        if checks.get("has_embedded_subtitles") is not True:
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
    if not outputs:
        print(
            "Daily deliverable status: BLOCKED (no approved video outputs). "
            "Workflow completed safely; this is not a production success."
        )
        return 0
    print(f"Daily deliverables verified: {len(outputs)} video(s)")
    for path in outputs:
        print(f" - {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
