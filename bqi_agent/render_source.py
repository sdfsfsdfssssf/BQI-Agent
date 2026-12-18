from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .render import _probe_duration, _scaled_srt


def render_source_video(
    source_path: str | Path,
    voice_path: str | Path,
    subtitle_path: str | Path,
    output_path: str | Path,
    video_format: str,
    ffmpeg: str = "ffmpeg",
) -> Path:
    """Render only real source footage; never loop/repeat footage to fake duration."""
    if video_format not in {"long", "short"}:
        raise ValueError("video_format must be long or short")
    source, voice, subtitles, output = map(Path, (source_path, voice_path, subtitle_path, output_path))
    for path in (source, voice, subtitles):
        if not path.is_file() or path.stat().st_size == 0:
            raise FileNotFoundError(f"Thiếu media đầu vào: {path}")

    voice_duration = _probe_duration(voice)
    source_duration = _probe_duration(source)
    if source_duration + 0.75 < voice_duration:
        raise ValueError(
            "BLOCKED: video nguồn ngắn hơn lời thuyết minh "
            f"({source_duration:.1f}s nguồn / {voice_duration:.1f}s lời đọc); "
            "không lặp footage để kéo dài video. Cần nguồn dài hơn hoặc biên tập lại kịch bản."
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    width, height = (1920, 1080) if video_format == "long" else (1080, 1920)
    stamps = re.findall(r"(\d{2}):(\d{2}):(\d{2}),(\d{3})", subtitles.read_text(encoding="utf-8"))
    if not stamps:
        raise ValueError("Tệp phụ đề không có timestamp hợp lệ.")
    end_ms = max(
        (((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms))
        for h, m, s, ms in stamps
    )
    if end_ms <= 0:
        raise ValueError("Thời lượng phụ đề không hợp lệ.")

    synced_subtitles = output.with_suffix(".synced.srt")
    _scaled_srt(subtitles, synced_subtitles, voice_duration / (end_ms / 1000.0))
    if video_format == "short":
        # Fill the vertical frame by center-cropping landscape footage instead of
        # shrinking it into a small letterboxed image. Keep the original footage.
        video_filter = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},"
            "fps=25,setsar=1,format=yuv420p"
        )
    else:
        # Preserve the complete source frame for long-form landscape output.
        video_filter = (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,"
            "fps=25,setsar=1,format=yuv420p"
        )
    command = [
        ffmpeg, "-y", "-i", str(source), "-i", str(voice), "-i", str(synced_subtitles),
        "-t", f"{voice_duration:.3f}", "-vf", video_filter,
        "-map", "0:v:0", "-map", "1:a:0", "-map", "2:0",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-c:s", "mov_text", "-shortest", "-movflags", "+faststart", str(output),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=1800, check=False)
    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        detail = (result.stderr or result.stdout or "FFmpeg render failed")[-3000:]
        raise RuntimeError(f"Dựng video nguồn thất bại: {detail}")
    return output
