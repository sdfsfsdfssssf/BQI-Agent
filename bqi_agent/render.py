from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any


def _duration(time_range: str) -> float:
    value = time_range.replace("–", "-")
    start, end = value.split("-", 1)
    def seconds(stamp: str) -> int:
        minutes, secs = stamp.strip().split(":")
        return int(minutes) * 60 + int(secs)
    return float(seconds(end) - seconds(start))


def _run_ffmpeg(args: list[str], executable: str = "ffmpeg", timeout: int = 900) -> None:
    try:
        result = subprocess.run([executable, *args], capture_output=True, text=True,
                                timeout=timeout, check=False)
    except FileNotFoundError as exc:
        raise RuntimeError("Không tìm thấy FFmpeg. Hãy cài FFmpeg và thêm vào PATH.") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout or "FFmpeg failed").strip()
        raise RuntimeError(f"FFmpeg kết xuất thất bại: {detail[-2500:]}")


def render_preview(
    plan_path: str | Path,
    rank: int,
    video_format: str,
    output_path: str | Path | None = None,
    voice_path: str | Path | None = None,
    ffmpeg: str = "ffmpeg",
) -> Path:
    """Render a preview from original generated scene cards. Never publishes or fetches media."""
    if video_format not in {"long", "short"}:
        raise ValueError("video_format must be 'long' or 'short'")
    plan_file = Path(plan_path)
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    idea = next((x for x in plan.get("ideas", []) if int(x.get("rank", 0)) == rank), None)
    if idea is None:
        raise ValueError(f"Không tìm thấy ý tưởng rank={rank}")
    script_key = "long_video" if video_format == "long" else "short_video"
    script = idea["scripts"][script_key]
    entries = script.get("sections") if video_format == "long" else script.get("beats")
    if not entries:
        raise ValueError("Kịch bản không có cảnh để dựng")
    folder = plan_file.parent / "production" / f"idea-{rank:02d}-{video_format}"
    visuals_manifest = folder / "visuals-manifest.json"
    if not visuals_manifest.is_file():
        raise FileNotFoundError("Chưa có visuals-manifest.json; hãy chạy visuals_cli trước.")
    visual_data = json.loads(visuals_manifest.read_text(encoding="utf-8"))
    if visual_data.get("third_party_media_used") is not False:
        raise ValueError("Preview chỉ chấp nhận bộ ảnh gốc do agent tạo.")
    image_paths = [Path(p) for p in visual_data.get("files", [])]
    if len(image_paths) != len(entries) or not all(p.is_file() for p in image_paths):
        raise ValueError("Thiếu ảnh cảnh hoặc số ảnh không khớp kịch bản.")
    audio = Path(voice_path).expanduser() if voice_path else plan_file.parent / "production" / f"idea-{rank:02d}-{video_format}-voice.wav"
    if voice_path and not audio.is_file():
        raise FileNotFoundError(f"Không tìm thấy voice WAV: {audio}")
    if output_path is None:
        output = folder / f"preview-{video_format}.mp4"
    else:
        output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    srt = plan_file.parent / "production" / f"idea-{rank:02d}-{video_format}.srt"
    if not srt.is_file():
        raise FileNotFoundError(f"Không tìm thấy phụ đề: {srt}")

    # Use one looping input per image. This is more reliable than treating stills as
    # single-frame files in the concat demuxer, and gives each scene an explicit duration.
    args: list[str] = ["-y"]
    for image, entry in zip(image_paths, entries):
        args += ["-loop", "1", "-framerate", "25", "-t", f"{_duration(entry['time']):.3f}", "-i", str(image)]
    filter_parts = []
    video_labels = []
    for index in range(len(image_paths)):
        label = f"v{index}"
        filter_parts.append(
            f"[{index}:v]scale=1920:1080:force_original_aspect_ratio=decrease,"
            f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=25,format=yuv420p[{label}]"
            if video_format == "long" else
            f"[{index}:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
            f"pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=25,format=yuv420p[{label}]"
        )
        video_labels.append(f"[{label}]")
    filter_parts.append("".join(video_labels) + f"concat=n={len(image_paths)}:v=1:a=0[vout]")
    # Add every input before output options: FFmpeg applies options positionally.
    audio_index = len(image_paths)
    if audio.is_file():
        args += ["-i", str(audio)]
    subtitle_index = audio_index + (1 if audio.is_file() else 0)
    args += ["-i", str(srt)]
    args += ["-filter_complex", ";".join(filter_parts), "-map", "[vout]"]
    if audio.is_file():
        args += ["-map", f"{audio_index}:a:0", "-c:a", "aac", "-b:a", "192k", "-shortest"]
    else:
        args += ["-an"]
    args += ["-map", f"{subtitle_index}:0", "-c:s", "mov_text",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)]
    _run_ffmpeg(args, executable=ffmpeg)
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("FFmpeg không tạo được tệp MP4.")
    manifest_path = plan_file.parent / "production" / f"idea-{rank:02d}-{video_format}-manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["render_status"] = "preview_rendered_not_publishable"
        manifest["preview_file"] = str(output)
        manifest["audio_included"] = audio.is_file()
        manifest["subtitle_sidecar"] = str(srt)
        manifest["publishing_status"] = "disabled"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return output
