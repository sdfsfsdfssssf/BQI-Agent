from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any


def diarize_segments(
    video_path: Path,
    rows: list[dict[str, Any]],
    pipeline: Any | None = None,
    min_overlap_seconds: float = 0.15,
) -> dict[str, Any]:
    """Assign anonymous speaker turns using optional pyannote; never identify people."""
    if pipeline is None:
        token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_HUB_TOKEN")
        if not token:
            raise RuntimeError(
                "Diarization cần HF_TOKEN/HUGGINGFACE_HUB_TOKEN và quyền truy cập "
                "model pyannote/speaker-diarization-community-1."
            )
        try:
            from pyannote.audio import Pipeline
        except ImportError as exc:
            raise RuntimeError(
                "Thiếu pyannote.audio. Cài requirements-diarization.txt để bật diarization."
            ) from exc
        pipeline = Pipeline.from_pretrained(
            "pyannote/speaker-diarization-community-1", token=token
        )
    output = pipeline(str(video_path))
    annotation = getattr(output, "speaker_diarization", output)
    turns: list[tuple[float, float, str]] = []
    for segment, _, speaker in annotation.itertracks(yield_label=True):
        turns.append((float(segment.start), float(segment.end), str(speaker)))
    if not turns:
        raise RuntimeError("Pyannote không phát hiện được lượt người nói.")
    speaker_ids: dict[str, str] = {}
    for row in rows:
        start, end = float(row["start"]), float(row["end"])
        overlap_by_speaker: dict[str, float] = {}
        for turn_start, turn_end, label in turns:
            overlap = max(0.0, min(end, turn_end) - max(start, turn_start))
            if overlap:
                overlap_by_speaker[label] = overlap_by_speaker.get(label, 0.0) + overlap
        if not overlap_by_speaker:
            row["speaker"] = None
            continue
        label, overlap = max(overlap_by_speaker.items(), key=lambda item: item[1])
        if overlap < min_overlap_seconds:
            row["speaker"] = None
            continue
        if label not in speaker_ids:
            speaker_ids[label] = f"SPEAKER_{len(speaker_ids):02d}"
        row["speaker"] = speaker_ids[label]
        row["speaker_assignment"] = "audio_diarization_pending_visual_identity_review"
    return {
        "status": "audio_diarization_pending_visual_identity_review",
        "model": "pyannote/speaker-diarization-community-1",
        "speakers_detected": len(speaker_ids),
        "unassigned_segments": sum(row.get("speaker") is None for row in rows),
        "notice": "Speaker IDs chỉ là cụm giọng âm thanh; chưa xác định nhân vật trên hình.",
    }


def transcribe_video(
    video_path: Path,
    output_dir: Path,
    model_size: str = "base",
    diarize: bool = False,
    diarization_pipeline: Any | None = None,
) -> dict[str, Any]:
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

    diarization_report = {"status": "not_performed"}
    if diarize:
        diarization_report = diarize_segments(
            video_path, rows, pipeline=diarization_pipeline
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = video_path.stem
    payload = {
        "source_file": video_path.name,
        "language": getattr(info, "language", "zh"),
        "language_probability": getattr(info, "language_probability", None),
        "model": model_size,
        "device": "cpu",
        "segments": rows,
        "diarization": diarization_report,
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
    return {"video": video_path.name, "segments": len(rows), "json": str(json_path), "srt": str(srt_path), "diarization": diarization_report["status"]}


def main() -> int:
    parser = argparse.ArgumentParser(description="Chinese ASR for authorized Douyin source files.")
    parser.add_argument("input_dir", nargs="?", type=Path, default=Path("source-intake"))
    parser.add_argument("model_size", nargs="?", default="base")
    parser.add_argument(
        "--diarize", action="store_true",
        help="Optional pyannote speaker clustering; requires model access and HF_TOKEN.",
    )
    args = parser.parse_args()
    videos = sorted(args.input_dir.glob("*.mp4"))
    if not videos:
        raise SystemExit(f"No MP4 source assets found in {args.input_dir}.")
    output_dir = args.input_dir / "transcripts"
    reports = []
    for video in videos:
        print(f"Transcribing {video.name} with faster-whisper/{args.model_size} on CPU...")
        reports.append(transcribe_video(
            video, output_dir, args.model_size, diarize=args.diarize
        ))
    summary = {
        "model": args.model_size,
        "transcripts": reports,
        "translation": "not_performed",
        "diarization": "performed" if args.diarize else "not_performed",
    }
    (output_dir / "transcription-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
