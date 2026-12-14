from __future__ import annotations

import argparse

from bqi_agent.render_assembly import render_footage_assembly


def main() -> int:
    parser = argparse.ArgumentParser(description="Render a human-selected real-footage edit plan.")
    parser.add_argument("edit_plan", help="Path to version-1 JSON edit plan.")
    parser.add_argument("--output", help="Optional MP4 output path.")
    args = parser.parse_args()
    result = render_footage_assembly(args.edit_plan, args.output)
    print(f"Internal preview rendered: {result}")
    print("Publishing remains disabled; human review is still required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
