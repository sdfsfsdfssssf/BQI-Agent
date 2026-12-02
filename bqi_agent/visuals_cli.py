from __future__ import annotations

import argparse

from .visuals import create_visual_package


def main() -> int:
    parser = argparse.ArgumentParser(description="Create original visual scene cards for a BQI draft.")
    parser.add_argument("--plan", required=True, help="Path to a generated plan JSON")
    parser.add_argument("--rank", type=int, default=1, help="Idea rank (starts at 1)")
    parser.add_argument("--format", choices=("long", "short"), default="short")
    parser.add_argument("--output", default="output", help="Output directory")
    args = parser.parse_args()
    paths = create_visual_package(args.plan, args.rank, args.format, args.output)
    print(f"Created {len(paths)} original scene cards:")
    for path in paths:
        print(path)
    print("Preview assets only: script approval, licensed assets, voice and final QC are still required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
