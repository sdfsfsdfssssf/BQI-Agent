from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


def _subtitle_end_seconds(path: Path, ffprobe: str) -> float:
    try:
        result = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "s:0", "-show_packets",
             "-show_entries", "packet=pts_time,duration_time", "-of", "json", str(path)],
            capture_output=True, text=True, timeout=60, check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("Không tìm thấy ffprobe để kiểm tra thời lượng phụ đề.") from exc
    if result.returncode:
        raise RuntimeError(f"Không đọc được packet phụ đề: {(result.stderr or result.stdout)[-1200:]}")
    packets = json.loads(result.stdout).get("packets", [])
    ends = []
    for packet in packets:
        try:
            start = float(packet.get("pts_time", 0))
            duration = float(packet.get("duration_time", 0))
            ends.append(start + duration)
        except (TypeError, ValueError):
            continue
    return max(ends, default=0.0)


def inspect_video(path: str | Path, video_format: str, ffprobe: str = "ffprobe") -> dict[str, Any]:
    file_path = Path(path)
    if video_format not in {"long", "short"}:
        raise ValueError("video_format must be 'long' or 'short'")
    if not file_path.is_file() or file_path.stat().st_size == 0:
        raise FileNotFoundError(f"Video không tồn tại hoặc rỗng: {file_path}")
    try:
        result = subprocess.run(
            [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(file_path)],
            capture_output=True, text=True, timeout=60, check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("Không tìm thấy ffprobe. Hãy cài FFmpeg.") from exc
    if result.returncode:
        raise RuntimeError(f"ffprobe thất bại: {(result.stderr or result.stdout)[-1500:]}")
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    subtitle = next((s for s in streams if s.get("codec_type") == "subtitle"), None)
    if not video:
        raise ValueError("MP4 không có video stream.")
    width, height = int(video.get("width", 0)), int(video.get("height", 0))
    duration = float((data.get("format") or {}).get("duration", 0) or 0)
    audio_duration = float((audio or {}).get("duration", 0) or 0)
    subtitle_duration = _subtitle_end_seconds(file_path, ffprobe) if subtitle else 0.0
    expected_width, expected_height = (1080, 1920) if video_format == "short" else (1920, 1080)
    expected = (height > width) if video_format == "short" else (width > height)
    checks = {
        "has_video": True,
        "orientation_matches": expected,
        "resolution_at_least_720p": min(width, height) >= 720,
        "resolution_matches_render_target": (width, height) == (expected_width, expected_height),
        "duration_positive": duration > 0,
        "has_audio": audio is not None and audio_duration > 0,
        "audio_duration_matches_video": audio is not None and abs(audio_duration - duration) <= 1.5,
        "has_embedded_subtitles": subtitle is not None and subtitle.get("codec_name") == "mov_text",
        "subtitle_duration_matches_video": subtitle is not None and subtitle_duration > 0 and abs(subtitle_duration - duration) <= 1.5,
        "h264_video": video.get("codec_name") == "h264",
    }
    digest = hashlib.sha256()
    with file_path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return {
        "file": str(file_path.resolve()),
        "file_size_bytes": file_path.stat().st_size,
        "sha256": digest.hexdigest(),
        "format": video_format,
        "width": width,
        "height": height,
        "duration_seconds": duration,
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name") if audio else None,
        "audio_duration_seconds": audio_duration,
        "subtitle_codec": subtitle.get("codec_name") if subtitle else None,
        "subtitle_duration_seconds": subtitle_duration,
        "checks": checks,
        "passed_preview_technical_qc": all(checks.values()),
        "note": "Kỹ thuật đạt không đồng nghĩa đã duyệt nội dung hoặc bản quyền.",
    }


def save_video_qc(video_path: str | Path, video_format: str, output_path: str | Path | None = None,
                  ffprobe: str = "ffprobe") -> dict[str, Any]:
    report = inspect_video(video_path, video_format, ffprobe)
    target = Path(output_path) if output_path else Path(video_path).with_suffix(".qc.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
