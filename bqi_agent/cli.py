from __future__ import annotations

import argparse

from .config import load_config
from .pipeline import run_pipeline


def main() -> int:
    parser = argparse.ArgumentParser(description="BQI YouTube Agent – research and planning")
    parser.add_argument("command", choices=["run"], help="Pipeline command")
    parser.add_argument("--dry-run", action="store_true", help="Run research and planning only")
    args = parser.parse_args()

    config = load_config()
    plan, json_path, md_path = run_pipeline(config, dry_run=args.dry_run)
    print("Mode:", "DRY RUN (research only)" if args.dry_run else "PRODUCTION")
    print(f"Research items: {plan['collected_count']}")
    print(f"Accepted ideas: {plan['accepted_count']}")
    print(f"JSON report: {json_path}")
    print(f"Markdown report: {md_path}")
    publishing_enabled = bool(plan["publishing_enabled"]) and not args.dry_run
    print("Publishing: ENABLED" if publishing_enabled else "Publishing: DISABLED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
