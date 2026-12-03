from __future__ import annotations

import argparse
import json

from .media_qc import save_video_qc


def main() -> int:
    parser = argparse.ArgumentParser(description="Run technical QC on a BQI preview MP4.")
    parser.add_argument("--video", required=True)
    parser.add_argument("--format", choices=("long", "short"), required=True)
    parser.add_argument("--output")
    args = parser.parse_args()
    report = save_video_qc(args.video, args.format, args.output)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed_preview_technical_qc"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
