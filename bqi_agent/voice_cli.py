from __future__ import annotations

import argparse

from .voice import synthesize_plan_item


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Vietnamese narration with VieNeu-TTS or configured Piper fallback")
    parser.add_argument("--plan", required=True, help="Path to output/plan-YYYY-MM-DD.json")
    parser.add_argument("--rank", required=True, type=int, help="Idea rank in the daily plan")
    parser.add_argument("--format", required=True, choices=["long", "short"])
    parser.add_argument("--model", help="Optional Piper ONNX model path; used only when BQI_TTS_PROVIDER=piper")
    args = parser.parse_args()
    output = synthesize_plan_item(args.plan, args.rank, args.format, args.model)
    print(f"Voice generated: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
