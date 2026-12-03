from __future__ import annotations

import argparse

from .render import render_preview


def main() -> int:
    parser = argparse.ArgumentParser(description="Render a non-publishable BQI MP4 preview.")
    parser.add_argument("--plan", required=True)
    parser.add_argument("--rank", type=int, default=1)
    parser.add_argument("--format", choices=("long", "short"), default="short")
    parser.add_argument("--voice", help="Optional WAV voice-over file")
    parser.add_argument("--output", help="Optional MP4 output path")
    args = parser.parse_args()
    output = render_preview(args.plan, args.rank, args.format, args.output, args.voice)
    print(f"Preview rendered: {output}")
    print("Preview only: editorial approval, media checks, technical QC and YouTube authorization are separate release requirements.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
