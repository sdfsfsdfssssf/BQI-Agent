from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from bqi_agent.release_selection import select_release_candidate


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


def verify_plan(plan_path: str | Path, formats: tuple[str, ...] = ("long", "short")) -> list[str]:
    plan_file = Path(plan_path)
    plan = _read_json(plan_file, "plan", [])
    if plan is None:
        raise RuntimeError(f"Không đọc được kế hoạch: {plan_file}")
    ideas = plan.get("ideas") or []
    if not ideas:
        raise RuntimeError("NO_CANDIDATE: Không có ý tưởng đủ điều kiện cho ngày này.")

    idea = select_release_candidate(ideas)
    if idea is None:
        raise RuntimeError(
            "BLOCKED: source-led quality gate is missing. "
            "Không có ý tưởng nguồn đã xác minh và vượt qua cổng chất lượng cho cả video dài và Short."
        )
    rank = int(idea["rank"])
    scripts = idea.get("scripts") or {}
    if not formats or any(fmt not in {"long", "short"} for fmt in formats):
        raise ValueError("formats must contain long and/or short")
    approval_keys = tuple("long_video" if fmt == "long" else "short_video" for fmt in formats)
    approvals = [
        (scripts.get(key) or {}).get("approval") or {}
        for key in approval_keys
    ]
    if not all(item.get("passed") is True for item in approvals):
        raise RuntimeError(
            "BLOCKED: source-led editorial approval is missing. "
            "No video deliverable is claimed; see the plan and release audit."
        )
    errors: list[str] = []
    production = plan_file.parent / "production"

    if not formats or any(fmt not in {"long", "short"} for fmt in formats):
        raise ValueError("formats must contain long and/or short")
    for fmt in formats:
        stem = f"idea-{rank:02d}-{fmt}"
        video = production / stem / f"preview-{fmt}.mp4"
        voice = production / f"{stem}-voice.wav"
        manifest_path = production / f"{stem}-manifest.json"
        qc_path = video.with_suffix(".qc.json")
        if manifest_path.is_file():
            early_manifest = _read_json(manifest_path, fmt + " manifest", [])
            if early_manifest and early_manifest.get("source_download_status") == "blocked":
                raise RuntimeError(
                    "BLOCKED: không tải được video nguồn hoặc không có căn cứ quyền sử dụng. "
                    + str(early_manifest.get("source_download_error") or "")
                )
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
    return [str(production / f"idea-{rank:02d}-{fmt}" / f"preview-{fmt}.mp4") for fmt in formats]


def _set_github_output(ready: bool) -> None:
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with Path(output_path).open("a", encoding="utf-8") as handle:
            handle.write(f"ready={'true' if ready else 'false'}\n")


def _is_expected_block(message: str) -> bool:
    return message.startswith(("BLOCKED:", "NO_CANDIDATE:"))


def _write_step_summary(status: str, message: str, outputs: list[str] | None = None) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return
    lines = [f"## BQI daily production: {status}", "", message]
    if outputs:
        lines.extend(["", "Verified deliverables:", *[f"- `{path}`" for path in outputs]])
    with Path(summary_path).open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Strict daily output verification")
    parser.add_argument("--plan", help="Path to generated plan JSON")
    parser.add_argument("--format", choices=("long", "short", "both"), default="both",
                        help="Verify one deliverable independently or both (default)")
    args = parser.parse_args()
    if args.plan:
        plan_path = Path(args.plan)
    else:
        plans = sorted(Path("output").glob("plan-*.json"))
        if not plans:
            message = "Không tìm thấy plan; không có video nào được tạo hoặc đăng."
            print(f"::warning::{message}")
            print(f"DAILY STATUS: BLOCKED — {message}")
            _write_step_summary("BLOCKED", message)
            _set_github_output(False)
            return 1
        plan_path = plans[-1]
    try:
        formats = ("long", "short") if args.format == "both" else (args.format,)
        outputs = verify_plan(plan_path, formats=formats)
    except RuntimeError as exc:
        message = str(exc)
        status = "BLOCKED" if _is_expected_block(message) else "FAILED"
        print(f"::warning::{status}: {message}" if status == "BLOCKED" else f"::error::{status}: {message}")
        print(f"DAILY STATUS: {status}: {message}")
        _write_step_summary(status, message)
        _set_github_output(False)
        return 1 if _is_expected_block(message) else 2
    _set_github_output(True)
    _write_step_summary("READY", f"Đã xác minh {args.format} độc lập.", outputs)
    print(f"Daily deliverables verified for {args.format}: {len(outputs)} video(s)")
    for path in outputs:
        print(f" - {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
