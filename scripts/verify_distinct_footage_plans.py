from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def source_hashes(plan_path: Path, expected_format: str) -> set[str]:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if not isinstance(plan, dict) or plan.get("video_format") != expected_format:
        raise ValueError(f"{plan_path}: expected video_format={expected_format!r}.")
    segments = plan.get("segments")
    if not isinstance(segments, list):
        raise ValueError(f"{plan_path}: segments must be a list.")
    values = set()
    for segment in segments:
        if not isinstance(segment, dict):
            raise ValueError(f"{plan_path}: each segment must be an object.")
        digest = str(segment.get("sha256", "")).lower()
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"{plan_path}: segment is missing a valid SHA-256 source identity.")
        values.add(digest)
    if not values:
        raise ValueError(f"{plan_path}: no source footage is listed.")
    return values


def verify_distinct_sources(long_plan: Path, short_plan: Path) -> None:
    long_hashes = source_hashes(long_plan, "long")
    short_hashes = source_hashes(short_plan, "short")
    overlap = long_hashes & short_hashes
    if overlap:
        raise ValueError(
            "Long video and Short reuse the same source footage asset(s): "
            + ", ".join(sorted(overlap))
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Ensure long and Short use disjoint source footage assets.")
    parser.add_argument("long_plan", type=Path)
    parser.add_argument("short_plan", type=Path)
    args = parser.parse_args()
    verify_distinct_sources(args.long_plan, args.short_plan)
    print("PASS: long video and Short use disjoint source footage assets.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
