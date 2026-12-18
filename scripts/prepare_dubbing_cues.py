#!/usr/bin/env python3
"""Prepare human-editable Vietnamese dubbing cues from bilingual transcript drafts.

Existing anonymous audio-diarization labels may be carried forward. No visual identity
or voice assignment is inferred; every cue remains pending human review.
"""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path

FIELDS = [
    "cue_id", "start", "end", "text_zh", "text_vi",
    "speaker_id", "speaker_name", "voice_id", "delivery_style",
    "visual_match_note", "review_status",
]

def build_dubbing_sheet(source: Path, output_dir: Path) -> dict:
    payload = json.loads(source.read_text(encoding="utf-8"))
    segments = payload.get("segments")
    if not isinstance(segments, list) or not segments:
        raise ValueError(f"Không có segments hợp lệ: {source}")
    rows = []
    for index, seg in enumerate(segments, 1):
        start, end = float(seg.get("start", 0)), float(seg.get("end", 0))
        if start < 0 or end <= start:
            raise ValueError(f"Timestamp không hợp lệ ở cue {index}")
        rows.append({
            "cue_id": f"C{index:04d}",
            "start": f"{start:.3f}",
            "end": f"{end:.3f}",
            "text_zh": str(seg.get("text_zh") or seg.get("source_text") or ""),
            "text_vi": str(seg.get("text_vi") or seg.get("translation_vi") or seg.get("vietnamese_translation") or ""),
            # Reuse audio diarization labels when present; never infer visual identity.
            "speaker_id": str(seg.get("speaker_id") or seg.get("speaker") or ""),
            "speaker_name": str(seg.get("visual_character_name") or ""),
            "voice_id": "",
            "delivery_style": "",
            "visual_match_note": str(seg.get("visual_match_note") or ""),
            "review_status": (
                "pending_visual_identity_and_voice_review"
                if seg.get("speaker_id") or seg.get("speaker")
                else "pending_human_speaker_and_visual_review"
            ),
        })
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = source.name.removesuffix(".bilingual.zh-vi.json")
    csv_path = output_dir / f"{stem}.dubbing-cues.csv"
    json_path = output_dir / f"{stem}.dubbing-cues.json"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    result = {
        "source_file": payload.get("source_file"),
        "cue_count": len(rows),
        "language": "vi",
        "speaker_diarization": (
            "audio_labels_imported_visual_identity_unverified"
            if any(row["speaker_id"] for row in rows) else "not_performed"
        ),
        "human_review_required": True,
        "automatic_voice_assignment": False,
        "cues": rows,
        "voice_assignment_guidance": (
            "speaker_id chỉ là nhãn cụm giọng từ âm thanh. Chỉ điền speaker_name/voice_id "
            "sau khi đối chiếu nhân vật trên hình; không suy đoán danh tính từ ASR."
        ),
    }
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"source": source.name, "cue_count": len(rows), "csv": str(csv_path), "json": str(json_path)}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    files = sorted(args.input_dir.glob("*.bilingual.zh-vi.json"))
    if not files:
        raise SystemExit(f"Không tìm thấy bản dịch song ngữ trong {args.input_dir}")
    print(json.dumps([build_dubbing_sheet(path, args.output_dir) for path in files], ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
