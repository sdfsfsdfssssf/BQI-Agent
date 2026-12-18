from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from .render import _probe_duration, _scaled_srt


def _subtitle_cleanup_filter(width: int, height: int, raw: str | None = None) -> str | None:
    """Build an optional manually calibrated FFmpeg delogo mask from normalized coordinates."""
    value = (raw if raw is not None else os.environ.get("BQI_SOURCE_SUBTITLE_REGION", "")).strip()
    if not value:
        return None
    try:
        x_ratio, y_ratio, w_ratio, h_ratio = (float(part.strip()) for part in value.split(","))
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "BQI_SOURCE_SUBTITLE_REGION phải có dạng x,y,w,h với tọa độ chuẩn hóa 0..1."
        ) from exc
    if not (
        0 <= x_ratio < 1 and 0 <= y_ratio < 1
        and 0 < w_ratio <= 1 and 0 < h_ratio <= 1
        and x_ratio + w_ratio <= 1 and y_ratio + h_ratio <= 1
    ):
        raise ValueError("Vùng xử lý phụ đề phải nằm hoàn toàn trong khung hình (0..1).")
    x = round(x_ratio * width)
    y = round(y_ratio * height)
    w = max(2, round(w_ratio * width))
    h = max(2, round(h_ratio * height))
    w = min(w, width - x)
    h = min(h, height - y)
    return f"delogo=x={x}:y={y}:w={w}:h={h}:show=0"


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

    output = output.resolve()
    source = source.resolve()
    voice = voice.resolve()
    subtitles = subtitles.resolve()
    synced_subtitles = output.with_suffix(".synced.srt")
    protected_inputs = {source, voice, subtitles}
    if output in protected_inputs:
        raise ValueError("Output MP4 không được ghi đè footage nguồn, voice WAV hoặc phụ đề đầu vào.")
    if synced_subtitles in protected_inputs:
        raise ValueError("Tệp phụ đề đồng bộ sẽ ghi đè một đầu vào; hãy đổi tên output MP4.")
    if synced_subtitles == output:
        raise ValueError("Đường dẫn MP4 và phụ đề đồng bộ bị xung đột.")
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
    cleanup_filter = _subtitle_cleanup_filter(width, height)
    if cleanup_filter:
        video_filter = f"{video_filter},{cleanup_filter}"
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
