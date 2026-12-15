from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def transcribe_video(video_path: Path, output_dir: Path, model_size: str = "small") -> dict[str, Any]:
    """Create a Chinese ASR draft; preserve silent footage as a visual-only source."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("Missing faster-whisper; install requirements-intake.txt.") from exc

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, info = model.transcribe(
        str(video_path), language="zh", task="transcribe", beam_size=5,
        vad_filter=True, condition_on_previous_text=True,
    )
    rows = []
    for segment in segments:
        text = str(segment.text or "").strip()
        if text:
            rows.append({
                "start": round(float(segment.start), 3),
                "end": round(float(segment.end), 3),
                "text_zh": text,
                "avg_logprob": round(float(getattr(segment, "avg_logprob", -99.0)), 4),
                "no_speech_probability": round(float(getattr(segment, "no_speech_prob", 1.0)), 4),
                "compression_ratio": round(float(getattr(segment, "compression_ratio", 0.0)), 4),
                "translation_vi": None,
                "speaker": None,
                "review_status": "asr_unverified",
            })
    logprobs = [row["avg_logprob"] for row in rows]
    mean_logprob = sum(logprobs) / len(logprobs) if logprobs else -99.0
    language_probability = float(getattr(info, "language_probability", 0.0) or 0.0)
    mean_no_speech = (sum(row["no_speech_probability"] for row in rows) / len(rows)) if rows else 1.0
    max_no_speech = max((row["no_speech_probability"] for row in rows), default=1.0)
    max_compression_ratio = max((row["compression_ratio"] for row in rows), default=99.0)
    # Whisper can emit fluent-looking hallucinations on music, silence, or noisy footage.
    # A high no_speech probability must block translation even when logprob looks strong.
    translation_ready = (
        bool(rows)
        and language_probability >= 0.75
        and mean_logprob >= -0.65
        and mean_no_speech <= 0.55
        and max_no_speech <= 0.85
        and max_compression_ratio <= 2.4
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = video_path.stem
    status = "draft_segments_detected" if rows else "no_speech_visual_review_only"
    payload = {
        "source_file": video_path.name,
        "language": getattr(info, "language", "zh"),
        "language_probability": getattr(info, "language_probability", None),
        "model": model_size,
        "device": "cpu",
        "status": status,
        "quality": {
            "mean_segment_logprob": round(mean_logprob, 4),
            "language_probability": round(language_probability, 4),
            "translation_ready": translation_ready,
            "mean_no_speech_probability": round(mean_no_speech, 4),
            "max_no_speech_probability": round(max_no_speech, 4),
            "max_compression_ratio": round(max_compression_ratio, 4),
            "thresholds": {
                "mean_segment_logprob_min": -0.65,
                "language_probability_min": 0.75,
                "mean_no_speech_probability_max": 0.55,
                "max_no_speech_probability": 0.85,
                "max_compression_ratio": 2.4,
            },
        },
        "segments": rows,
        "notice": (
            "Machine ASR draft only. Chinese transcript, Vietnamese translation, speaker identity and visual alignment require human review."
            if rows else
            "No speech segments detected. This is not a corrupt-file verdict; continue visual inspection and do not invent dialogue or dubbing."
        ),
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
        srt.extend([str(index), f"{stamp(row['start'])} --> {stamp(row['end'])}", row["text_zh"], ""])
    srt_path = output_dir / f"{stem}.transcript.zh.srt"
    srt_path.write_text("\n".join(srt), encoding="utf-8")
    return {"video": video_path.name, "segments": len(rows), "status": status,
            "json": str(json_path), "srt": str(srt_path)}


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
        try:
            reports.append(transcribe_video(video, output_dir, model_size))
        except Exception as exc:
            output_dir.mkdir(parents=True, exist_ok=True)
            report = {"video": video.name, "segments": 0, "status": "asr_error_visual_review_only",
                      "error": f"{type(exc).__name__}: {exc}"}
            (output_dir / f"{video.stem}.transcript.zh.json").write_text(
                json.dumps({"source_file": video.name, "status": report["status"],
                            "segments": [], "notice": report["error"]}, ensure_ascii=False, indent=2),
                encoding="utf-8")
            reports.append(report)
            print(f"[WARN] {video.name}: ASR unavailable; visual review can continue: {exc}", file=sys.stderr)
    summary = {
        "model": model_size,
        "transcripts": reports,
        "translation": "pending_quality_gate" if any(
            item.get("status") == "draft_segments_detected" for item in reports
        ) else "not_performed_no_speech",
        "translation_ready_videos": [
            item["video"] for item in reports
            if item.get("status") == "draft_segments_detected"
            and json.loads((output_dir / f"{Path(item['video']).stem}.transcript.zh.json").read_text(encoding="utf-8")).get("quality", {}).get("translation_ready")
        ],
    }
    (output_dir / "transcription-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
