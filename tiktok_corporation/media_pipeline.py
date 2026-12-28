from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

MEDIA_ROOT = Path(os.environ.get("BQI_MEDIA_DIR", "/tmp/bqi_media")).resolve()
OUTPUT_ROOT = (MEDIA_ROOT / "exports").resolve()
ASSET_ID = re.compile(r"^[a-f0-9]{24}$")


def asset_path(asset_id: str, kind: str) -> Path:
    if not ASSET_ID.fullmatch(str(asset_id or "")):
        raise ValueError("invalid_asset_id")
    suffix = {"video": ".mp4", "audio": ".wav"}.get(kind)
    if not suffix:
        raise ValueError("invalid_asset_kind")
    path = (MEDIA_ROOT / (asset_id + suffix)).resolve()
    if path.parent != MEDIA_ROOT or not path.is_file():
        raise ValueError("asset_not_found")
    return path



def probe_media(path: Path, ffprobe: str) -> dict:
    run = subprocess.run(
        [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True, text=True, timeout=30, check=False
    )
    if run.returncode != 0:
        raise ValueError("media_probe_failed")
    try:
        return json.loads(run.stdout)
    except (TypeError, json.JSONDecodeError):
        raise ValueError("media_probe_invalid_json")


def validate_rendered_media(info: dict) -> dict:
    streams = info.get("streams") or []
    video = next((item for item in streams if item.get("codec_type") == "video"), None)
    audio = next((item for item in streams if item.get("codec_type") == "audio"), None)
    subtitles = [item for item in streams if item.get("codec_type") == "subtitle"]
    if not video:
        raise ValueError("rendered_video_stream_missing")
    if not audio:
        raise ValueError("rendered_audio_stream_missing")
    if subtitles:
        raise ValueError("rendered_subtitle_stream_present")
    if (video.get("width"), video.get("height")) != (1080, 1920):
        raise ValueError("rendered_resolution_invalid")
    if video.get("codec_name") != "h264":
        raise ValueError("rendered_video_codec_invalid")
    if video.get("pix_fmt") != "yuv420p":
        raise ValueError("rendered_pixel_format_invalid")
    if audio.get("codec_name") != "aac":
        raise ValueError("rendered_audio_codec_invalid")
    try:
        duration = float((info.get("format") or {}).get("duration", 0))
        audio_duration = float(audio.get("duration", duration))
    except (TypeError, ValueError):
        raise ValueError("rendered_duration_invalid")
    if duration <= 0.5 or audio_duration <= 0:
        raise ValueError("rendered_duration_invalid")
    return {
        "passed": True, "resolution": "1080x1920", "video_codec": "h264",
        "pixel_format": "yuv420p", "audio_codec": "aac",
        "audio_stream_present": True, "subtitle_streams": 0,
        "duration_seconds": round(duration, 3)
    }


def inspect_rendered_video(job_id: str) -> dict:
    if not re.fullmatch(r"[a-f0-9]{12}", str(job_id or "")):
        raise ValueError("invalid_render_job_id")
    path = (OUTPUT_ROOT / (job_id + ".mp4")).resolve()
    if path.parent != OUTPUT_ROOT or not path.is_file() or path.stat().st_size <= 0:
        raise ValueError("rendered_video_not_found")
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("ffprobe_toolchain_unavailable")
    report = validate_rendered_media(probe_media(path, ffprobe))
    report["file_size_bytes"] = path.stat().st_size
    report["video_path"] = str(path)
    return report


def validate_asset_sizes(videos: list[Path], audio: Path) -> dict:
    """Enforce upload limits again on the server before invoking FFmpeg."""
    video_sizes = [path.stat().st_size for path in videos]
    audio_size = audio.stat().st_size
    if any(size <= 0 or size > 50 * 1024 * 1024 for size in video_sizes):
        raise ValueError("video_asset_size_invalid")
    if sum(video_sizes) > 120 * 1024 * 1024:
        raise ValueError("video_assets_total_size_exceeded")
    if audio_size <= 0 or audio_size > 15 * 1024 * 1024:
        raise ValueError("audio_asset_size_invalid")
    return {"video_total_bytes": sum(video_sizes), "audio_bytes": audio_size}


def render_vertical_video(payload: dict, job_id: str) -> dict:
    """Combine 1-8 uploaded, rights-cleared video scenes and narration into a clean 9:16 MP4."""
    evidence = payload.get("rights_evidence") or {}
    required = ("rights_owner", "commercial_use", "derivative_use", "proof_reference", "reviewed_by")
    missing = [key for key in required if not str(evidence.get(key, "")).strip()]
    if missing:
        raise ValueError("rights_evidence_incomplete:" + ",".join(missing))
    if evidence.get("manual_approval") is not True:
        raise ValueError("manual_rights_approval_required")

    scene_ids = payload.get("video_asset_ids")
    if scene_ids is None:
        scene_ids = [payload.get("video_asset_id")]
    if not isinstance(scene_ids, list) or not 1 <= len(scene_ids) <= 8:
        raise ValueError("video_scene_count_must_be_1_to_8")
    if any(not isinstance(item, str) for item in scene_ids) or len(set(scene_ids)) != len(scene_ids):
        raise ValueError("invalid_video_scene_asset_ids")
    videos = [asset_path(asset_id, "video") for asset_id in scene_ids]
    audio = asset_path(payload.get("audio_asset_id"), "audio")
    upload_sizes = validate_asset_sizes(videos, audio)
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("ffmpeg_toolchain_unavailable")

    for video in videos:
        input_info = probe_media(video, ffprobe)
        if not any(item.get("codec_type") == "video" for item in input_info.get("streams", [])):
            raise ValueError("uploaded_asset_is_not_valid_video")
    input_audio_info = probe_media(audio, ffprobe)
    if not any(item.get("codec_type") == "audio" for item in input_audio_info.get("streams", [])):
        raise ValueError("uploaded_narration_is_not_valid_audio")
    if not re.fullmatch(r"[a-f0-9]{12}", str(job_id or "")):
        raise ValueError("invalid_render_job_id")

    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    output = (OUTPUT_ROOT / (job_id + ".mp4")).resolve()
    if output.parent != OUTPUT_ROOT:
        raise ValueError("invalid_output_path")

    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
    for video in videos:
        command.extend(["-i", str(video)])
    audio_index = len(videos)
    command.extend(["-i", str(audio)])
    filters = []
    for index in range(len(videos)):
        filters.append(
            f"[{index}:v:0]scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,setsar=1,fps=30,format=yuv420p[v{index}]"
        )
    joined = "".join(f"[v{index}]" for index in range(len(videos)))
    filters.append(f"{joined}concat=n={len(videos)}:v=1:a=0[vout]")
    command.extend([
        "-filter_complex", ";".join(filters),
        "-map", "[vout]", "-map", f"{audio_index}:a:0", "-shortest",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart", "-sn", "-dn", str(output)
    ])
    run = subprocess.run(command, capture_output=True, text=True, timeout=900, check=False)
    if run.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        output.unlink(missing_ok=True)
        raise RuntimeError("ffmpeg_render_failed")
    try:
        technical_qa = validate_rendered_media(probe_media(output, ffprobe))
    except Exception:
        output.unlink(missing_ok=True)
        raise
    return {
        "status": "rendered_not_published",
        "video_path": str(output),
        "download_name": output.name,
        "format": "mp4",
        "resolution": "1080x1920",
        "scene_count": len(videos),
        "upload_sizes": upload_sizes,
        "audio_source": "uploaded_narration",
        "captions": False,
        "rights_review": "manual_evidence_supplied_not_independently_verified",
        "publishable": False,
        "publication_status": "not_scheduled",
        "file_size_bytes": output.stat().st_size,
        "technical_qa": technical_qa,
    }
