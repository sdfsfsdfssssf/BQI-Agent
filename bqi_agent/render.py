from __future__ import annotations

import json
import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any


_TIMESTAMP = re.compile(r"(?<!\d)(\d{2}):(\d{2}):(\d{2}),(\d{3})(?!\d)")


def _duration(time_range: str) -> float:
    value = time_range.replace("–", "-")
    start, end = value.split("-", 1)
    def seconds(stamp: str) -> int:
        minutes, secs = stamp.strip().split(":")
        return int(minutes) * 60 + int(secs)
    return float(seconds(end) - seconds(start))


def _probe_duration(path: Path, ffprobe: str = "ffprobe") -> float:
    """Read audio duration using WAV, libsndfile, then ffprobe as a last resort."""
    try:
        with wave.open(str(path), "rb") as wav_file:
            duration = wav_file.getnframes() / float(wav_file.getframerate())
        if duration > 0:
            return duration
    except (wave.Error, EOFError, OSError, ZeroDivisionError):
        pass

    # VieNeu can emit WAV variants (for example float/extensible WAV) that
    # Python's wave module cannot parse. soundfile/librosa's libsndfile reader
    # handles these without requiring the separate ffprobe executable.
    try:
        import soundfile as sf
        info = sf.info(str(path))
        duration = float(info.duration)
        if duration > 0:
            return duration
    except Exception:
        # A malformed/unsupported WAV must not prevent the independent FFmpeg
        # decoder fallback from determining duration.
        pass

    # imageio-ffmpeg distributes the ffmpeg executable but not ffprobe.
    # FFmpeg prints container duration while probing the input, even though
    # it exits non-zero when no output target is supplied.
    try:
        probe = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", str(path)],
            capture_output=True, text=True, timeout=60, check=False,
        )
        diagnostic = (probe.stderr or "") + "\\n" + (probe.stdout or "")
        match = re.search(r"Duration:\\s*(\\d+):(\\d+):(\\d+(?:\\.\\d+)?)", diagnostic)
        if match:
            hours, minutes, seconds = match.groups()
            duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
            if duration > 0:
                return duration
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        pass

    try:
        result = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            capture_output=True, text=True, timeout=60, check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("Không đọc được thời lượng audio bằng wave/libsndfile và thiếu ffprobe.") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout or "ffprobe failed").strip()
        raise RuntimeError(f"Không đọc được thời lượng audio: {detail[-1200:]}")
    try:
        duration = float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError(f"ffprobe trả về thời lượng không hợp lệ: {result.stdout!r}") from exc
    if duration <= 0:
        raise RuntimeError("Tệp audio có thời lượng bằng 0.")
    return duration

def _scaled_srt(source: Path, destination: Path, factor: float) -> Path:
    if factor <= 0:
        raise ValueError("SRT timing scale must be positive")
    content = source.read_text(encoding="utf-8")

    def replace(match: re.Match[str]) -> str:
        hours, minutes, seconds, millis = map(int, match.groups())
        total_ms = ((hours * 60 + minutes) * 60 + seconds) * 1000 + millis
        scaled = max(0, round(total_ms * factor))
        h, remainder = divmod(scaled, 3_600_000)
        m, remainder = divmod(remainder, 60_000)
        s, ms = divmod(remainder, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(_TIMESTAMP.sub(replace, content), encoding="utf-8")
    return destination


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
    ffprobe: str = "ffprobe",
) -> Path:
    """Render original scene cards with scene timing and captions synced to actual voice duration."""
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
    has_audio = audio.is_file()
    output = folder / f"preview-{video_format}.mp4" if output_path is None else Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    source_srt = plan_file.parent / "production" / f"idea-{rank:02d}-{video_format}.srt"
    if not source_srt.is_file():
        raise FileNotFoundError(f"Không tìm thấy phụ đề: {source_srt}")

    nominal_durations = [_duration(entry["time"]) for entry in entries]
    nominal_total = sum(nominal_durations)
    if nominal_total <= 0:
        raise ValueError("Tổng thời lượng cảnh phải lớn hơn 0")
    if has_audio:
        audio_duration = _probe_duration(audio, ffprobe)
        timing_factor = audio_duration / nominal_total
        scene_durations = [duration * timing_factor for duration in nominal_durations]
        subtitle_path = _scaled_srt(source_srt, output.with_suffix(".srt"), timing_factor)
    else:
        audio_duration = None
        timing_factor = 1.0
        scene_durations = nominal_durations
        subtitle_path = source_srt

    args: list[str] = ["-y"]
    for image, duration in zip(image_paths, scene_durations):
        args += ["-loop", "1", "-framerate", "25", "-t", f"{duration:.6f}", "-i", str(image)]
    filter_parts = []
    video_labels = []
    for index in range(len(image_paths)):
        label = f"v{index}"
        width, height = (1920, 1080) if video_format == "long" else (1080, 1920)
        filter_parts.append(
            f"[{index}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},zoompan=z='min(zoom+0.00045,1.07)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={width}x{height}:fps=25,"
            f"setsar=1,format=yuv420p[{label}]"
        )
        video_labels.append(f"[{label}]")
    filter_parts.append("".join(video_labels) + f"concat=n={len(image_paths)}:v=1:a=0[vout]")
    audio_index = len(image_paths)
    if has_audio:
        args += ["-i", str(audio)]
    subtitle_index = audio_index + (1 if has_audio else 0)
    args += ["-i", str(subtitle_path)]
    args += ["-filter_complex", ";".join(filter_parts), "-map", "[vout]"]
    if has_audio:
        args += ["-map", f"{audio_index}:a:0", "-c:a", "aac", "-b:a", "192k"]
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
        manifest["audio_included"] = has_audio
        manifest["subtitle_sidecar"] = str(subtitle_path)
        manifest["nominal_script_duration_seconds"] = nominal_total
        manifest["rendered_audio_duration_seconds"] = audio_duration
        manifest["scene_timing_scale"] = timing_factor
        manifest["timing_sync_mode"] = "voice_duration_scaled" if has_audio else "script_timing_no_voice"
        manifest["visual_motion"] = "subtle_ken_burns_zoom_per_scene"
        manifest["render_style"] = "original_illustrated_cards_with_motion"
        manifest["publishing_status"] = "disabled"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return output
