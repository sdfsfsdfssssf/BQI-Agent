#!/usr/bin/env python3
"""Create editable segment-selection CSVs from sampled visual-review boards."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

FIELDS = [
    "segment_index", "in_seconds", "out_seconds", "text_zh", "text_vi",
    "translation_status", "include", "speaker_id", "voice_id",
    "visual_match_note", "review_status",
]


def build_template(review_json: Path, output_dir: Path) -> Path:
    payload = json.loads(review_json.read_text(encoding="utf-8"))
    segments = payload.get("segments")
    if not isinstance(segments, list) or not segments:
        raise ValueError(f"Visual review has no segments: {review_json}")
    rows = []
    for index, segment in enumerate(segments, 1):
        start = float(segment.get("start", 0))
        end = float(segment.get("end", 0))
        if start < 0 or end <= start:
            raise ValueError(f"Invalid source time range at visual-review segment {index}.")
        rows.append({
            "segment_index": str(segment.get("index", index)),
            "in_seconds": f"{start:.3f}",
            "out_seconds": f"{end:.3f}",
            "text_zh": str(segment.get("text_zh") or ""),
            "text_vi": str(segment.get("text_vi") or ""),
            "translation_status": str(segment.get("translation_status") or "not_available"),
            "include": "false",
            "speaker_id": "",
            "voice_id": "",
            "visual_match_note": "",
            "review_status": "pending",
        })
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = str(payload.get("source_video") or review_json.parent.name)
    stem = Path(stem).stem
    destination = output_dir / f"{stem}.footage-selections.csv"
    with destination.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description="Create human-editable footage selection sheets.")
    parser.add_argument("review_root", type=Path, help="Folder containing per-video visual-review.json files")
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    files = sorted(args.review_root.glob("*/visual-review.json"))
    if not files:
        raise SystemExit(f"No visual-review.json files found under {args.review_root}")
    results = [build_template(path, args.output_dir) for path in files]
    print(json.dumps({"selection_templates": [str(path) for path in results]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
