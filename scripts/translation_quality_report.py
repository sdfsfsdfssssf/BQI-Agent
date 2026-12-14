#!/usr/bin/env python3
"""Create conservative QA flags for machine-translated Chinese subtitle drafts.

This is a triage aid, not a semantic translation-quality score. It never approves
or rewrites translations and always keeps human review required.
"""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path

CJK = re.compile(r"[\\u3400-\\u4dbf\\u4e00-\\u9fff]")

def inspect_file(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    segments = data.get("segments") or []
    flags = []
    for index, segment in enumerate(segments, 1):
        zh = str(segment.get("text_zh") or "").strip()
        vi = str(segment.get("text_vi") or "").strip()
        if not zh:
            flags.append({"segment": index, "reason": "empty_source_text"})
        if not vi:
            flags.append({"segment": index, "reason": "empty_translation"})
        elif CJK.search(vi):
            flags.append({"segment": index, "reason": "possible_untranslated_chinese"})
        if zh and vi and len(vi) < 3 and len(zh) >= 6:
            flags.append({"segment": index, "reason": "suspiciously_short_translation"})
    return {
        "file": path.name,
        "source_file": data.get("source_file"),
        "segments": len(segments),
        "flag_count": len(flags),
        "flags": flags,
        "translation_status": "machine_translated_pending_human_review",
        "human_review_required": True,
        "semantic_quality_assessed": False,
    }

def build_report(input_dir: Path, output_dir: Path) -> dict:
    files = sorted(input_dir.glob("*.bilingual.zh-vi.json"))
    if not files:
        raise SystemExit(f"No bilingual translation drafts found in {input_dir}")
    reports = [inspect_file(path) for path in files]
    result = {
        "report_type": "heuristic_triage_only",
        "human_review_required": True,
        "automatic_approval": False,
        "files": reports,
        "total_segments": sum(item["segments"] for item in reports),
        "total_flags": sum(item["flag_count"] for item in reports),
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "translation-qa.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        "# Machine translation QA triage",
        "",
        "**Important:** heuristic flags only; semantic accuracy is not measured.",
        "All drafts remain pending human review. No translation is auto-approved.",
        "",
        "| File | Segments | Flags |",
        "|---|---:|---:|",
    ]
    for item in reports:
        lines.append(f"| {item['file']} | {item['segments']} | {item['flag_count']} |")
    for item in reports:
        lines.extend(["", f"## {item['file']}", ""])
        if not item["flags"]:
            lines.append("No heuristic flags; human review is still required.")
        else:
            for flag in item["flags"]:
                lines.append(f"- Segment {flag['segment']}: {flag['reason']}")
    (output_dir / "translation-qa.md").write_text("\\n".join(lines) + "\\n", encoding="utf-8")
    return result

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    report = build_report(args.input_dir, args.output_dir)
    print(json.dumps({k: report[k] for k in ("total_segments", "total_flags", "human_review_required")}, indent=2))

if __name__ == "__main__":
    main()
