from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def source_hashes(plan_path: Path) -> set[str]:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    values = set()
    for segment in plan.get("segments", []):
        digest = str(segment.get("sha256", "")).lower()
        if len(digest) != 64:
            raise ValueError(f"{plan_path}: segment is missing a SHA-256 source identity.")
        values.add(digest)
    if not values:
        raise ValueError(f"{plan_path}: no source footage is listed.")
    return values


def verify_distinct_sources(long_plan: Path, short_plan: Path) -> None:
    long_hashes = source_hashes(long_plan)
    short_hashes = source_hashes(short_plan)
    overlap = long_hashes & short_hashes
    if overlap:
        raise ValueError(
            "Long video and Short reuse the same source footage asset(s): "
            + ", ".join(sorted(overlap))
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Ensure long and Short use different source video assets.")
    parser.add_argument("long_plan", type=Path)
    parser.add_argument("short_plan", type=Path)
    args = parser.parse_args()
    verify_distinct_sources(args.long_plan, args.short_plan)
    print("PASS: long video and Short use disjoint source footage assets.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
