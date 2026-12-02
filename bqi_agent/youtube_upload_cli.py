from __future__ import annotations

import argparse
import json

from .youtube_upload import upload_approved_plan_item


def main() -> int:
    parser = argparse.ArgumentParser(description="Upload an approved BQI video to YouTube.")
    parser.add_argument("--plan", required=True)
    parser.add_argument("--rank", type=int, default=1)
    parser.add_argument("--format", choices=("long", "short"), required=True)
    parser.add_argument("--video", required=True)
    parser.add_argument("--privacy", choices=("private", "unlisted", "public"), default="private")
    args = parser.parse_args()
    result = upload_approved_plan_item(args.plan, args.rank, args.format, args.video, args.privacy)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
