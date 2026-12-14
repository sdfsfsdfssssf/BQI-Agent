#!/usr/bin/env python3
"""Build a strict real-footage edit plan from a human-approved segment CSV.

This adapter does not choose scenes, infer speakers, synthesize narration, or
grant reuse rights. It converts explicit human selections into the renderer's
version-1 edit-plan schema.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

REQUIRED_COLUMNS = {
    "include", "in_seconds", "out_seconds", "speaker_id", "voice_id",
    "visual_match_note", "review_status",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _inside_workspace(workspace: Path, value: str, label: str) -> Path:
    candidate = Path(value)
    if candidate.is_absolute():
        raise ValueError(f"{label} must be a relative path inside the plan folder.")
    resolved = (workspace / candidate).resolve()
    try:
        resolved.relative_to(workspace)
    except ValueError as exc:
        raise ValueError(f"{label} escapes the plan folder.") from exc
    if not resolved.is_file() or resolved.stat().st_size == 0:
        raise FileNotFoundError(f"{label} is missing or empty: {resolved}")
    return resolved


def build_edit_plan(
    workspace: Path,
    selections_csv: Path,
    source_video: str,
    voiceover: str,
    subtitles: str,
    video_format: str,
    output: Path | None = None,
    source_origin: str = "unknown",
    reuse_rights_status: str = "unknown",
) -> Path:
    if video_format not in {"long", "short"}:
        raise ValueError("video_format must be long or short.")
    workspace = workspace.resolve()
    csv_path = selections_csv if selections_csv.is_absolute() else workspace / selections_csv
    csv_path = csv_path.resolve()
    try:
        csv_path.relative_to(workspace)
    except ValueError as exc:
        raise ValueError("Selections CSV must be inside the plan folder.") from exc

    source = _inside_workspace(workspace, source_video, "source_video")
    voice = _inside_workspace(workspace, voiceover, "voiceover")
    subtitle = _inside_workspace(workspace, subtitles, "subtitles")

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = set(reader.fieldnames or [])
        missing = REQUIRED_COLUMNS - columns
        if missing:
            raise ValueError("Selection CSV missing columns: " + ", ".join(sorted(missing)))
        selected = []
        for row_number, row in enumerate(reader, 2):
            include = str(row.get("include", "")).strip().lower()
            if include not in {"1", "true", "yes", "y"}:
                continue
            if str(row.get("review_status", "")).strip().lower() != "approved":
                raise ValueError(f"Row {row_number}: selected footage is not human-approved.")
            if not str(row.get("visual_match_note", "")).strip():
                raise ValueError(f"Row {row_number}: visual_match_note is required.")
            if not str(row.get("speaker_id", "")).strip() or not str(row.get("voice_id", "")).strip():
                raise ValueError(f"Row {row_number}: speaker_id and voice_id must be explicitly mapped.")
            try:
                start = float(row["in_seconds"])
                end = float(row["out_seconds"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Row {row_number}: invalid in_seconds/out_seconds.") from exc
            if start < 0 or end <= start:
                raise ValueError(f"Row {row_number}: invalid trim range.")
            selected.append({
                "source": source.relative_to(workspace).as_posix(),
                "sha256": sha256_file(source),
                "in_seconds": start,
                "out_seconds": end,
                "speaker_id": str(row["speaker_id"]).strip(),
                "voice_id": str(row["voice_id"]).strip(),
                "visual_match_note": str(row["visual_match_note"]).strip(),
            })

    if not selected:
        raise ValueError("No rows marked include=true/1; no footage was selected.")
    plan: dict[str, Any] = {
        "version": 1,
        "video_format": video_format,
        "voiceover": voice.relative_to(workspace).as_posix(),
        "subtitles": subtitle.relative_to(workspace).as_posix(),
        "source_origin": source_origin,
        "reuse_rights_status": reuse_rights_status,
        "human_review_status": "approved_segment_selection",
        "human_visual_reviewed": True,
        "speaker_voice_mapping_reviewed": True,
        "segments": selected,
    }
    destination = output or (workspace / f"{video_format}-edit-plan.json")
    destination = destination.resolve()
    if destination.parent != workspace:
        raise ValueError("Output edit plan must be written directly inside the workspace.")
    destination.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert approved segment selections into a BQI footage edit plan.")
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--selections", type=Path, required=True, help="CSV path relative to workspace")
    parser.add_argument("--source", required=True, help="Source MP4 path relative to workspace")
    parser.add_argument("--voiceover", required=True, help="Vietnamese voiceover path relative to workspace")
    parser.add_argument("--subtitles", required=True, help="Vietnamese SRT path relative to workspace")
    parser.add_argument("--format", choices=("long", "short"), required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--source-origin", default="unknown")
    parser.add_argument("--reuse-rights-status", default="unknown")
    args = parser.parse_args()
    result = build_edit_plan(
        args.workspace, args.selections, args.source, args.voiceover, args.subtitles,
        args.format, args.output, args.source_origin, args.reuse_rights_status,
    )
    print(json.dumps({"edit_plan": str(result), "video_format": args.format}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
