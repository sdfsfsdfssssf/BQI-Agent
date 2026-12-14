from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def transcribe_video(video_path: Path, output_dir: Path, model_size: str = "base") -> dict[str, Any]:
    """Create a Chinese ASR draft with timestamps; never invent a Vietnamese translation."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("Missing faster-whisper; install requirements-intake.txt.") from exc

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, info = model.transcribe(
        str(video_path),
        language="zh",
        task="transcribe",
        beam_size=5,
        vad_filter=True,
        condition_on_previous_text=True,
    )
    rows = []
    for segment in segments:
        text = str(segment.text or "").strip()
        if not text:
            continue
        rows.append({
            "start": round(float(segment.start), 3),
            "end": round(float(segment.end), 3),
            "text_zh": text,
            "translation_vi": None,
            "speaker": None,
            "review_status": "asr_unverified",
        })
    if not rows:
        raise RuntimeError(f"No speech segments detected in {video_path.name}.")

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = video_path.stem
    payload = {
        "source_file": video_path.name,
        "language": getattr(info, "language", "zh"),
        "language_probability": getattr(info, "language_probability", None),
        "model": model_size,
        "device": "cpu",
        "segments": rows,
        "notice": "Machine ASR draft only. Chinese transcript, Vietnamese translation, speaker identity and visual alignment require human review.",
    }
    json_path = output_dir / f"{stem}.transcript.zh.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def stamp(seconds: float) -> str:
        millis = max(0, round(seconds * 1000))
        hours, rem = divmod(millis, 3_600_000)
        minutes, rem = divmod(rem, 60_000)
        secs, ms = divmod(rem, 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"

    srt = []
    for index, row in enumerate(rows, 1):
        srt.extend([
            str(index),
            f"{stamp(row['start'])} --> {stamp(row['end'])}",
            row["text_zh"],
            "",
        ])
    srt_path = output_dir / f"{stem}.transcript.zh.srt"
    srt_path.write_text("\n".join(srt), encoding="utf-8")
    return {"video": video_path.name, "segments": len(rows), "json": str(json_path), "srt": str(srt_path)}


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "source-intake")
    model_size = sys.argv[2] if len(sys.argv) > 2 else "base"
    videos = sorted(root.glob("*.mp4"))
    if not videos:
        raise SystemExit(f"No MP4 source assets found in {root}.")
    output_dir = root / "transcripts"
    reports = []
    for video in videos:
        print(f"Transcribing {video.name} with faster-whisper/{model_size} on CPU...")
        reports.append(transcribe_video(video, output_dir, model_size))
    summary = {"model": model_size, "transcripts": reports, "translation": "not_performed"}
    (output_dir / "transcription-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
