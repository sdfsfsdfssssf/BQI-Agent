from __future__ import annotations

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


def render_vertical_video(payload: dict, job_id: str) -> dict:
    """Combine an uploaded, rights-cleared video and narration audio into a clean 9:16 MP4."""
    evidence = payload.get("rights_evidence") or {}
    required = ("rights_owner", "commercial_use", "derivative_use", "proof_reference", "reviewed_by")
    missing = [key for key in required if not str(evidence.get(key, "")).strip()]
    if missing:
        raise ValueError("rights_evidence_incomplete:" + ",".join(missing))
    if evidence.get("manual_approval") is not True:
        raise ValueError("manual_rights_approval_required")

    video = asset_path(payload.get("video_asset_id"), "video")
    audio = asset_path(payload.get("audio_asset_id"), "audio")
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("ffmpeg_toolchain_unavailable")

    probe = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_type",
         "-of", "default=noprint_wrappers=1:nokey=1", str(video)],
        capture_output=True, text=True, timeout=20, check=False
    )
    if probe.returncode != 0 or "video" not in probe.stdout:
        raise ValueError("uploaded_asset_is_not_valid_video")

    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    output = (OUTPUT_ROOT / (job_id + ".mp4")).resolve()
    if output.parent != OUTPUT_ROOT:
        raise ValueError("invalid_output_path")
    command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(video), "-i", str(audio),
        "-filter:v", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
        "-map", "0:v:0", "-map", "1:a:0", "-shortest",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart", "-sn", "-dn", str(output)
    ]
    run = subprocess.run(command, capture_output=True, text=True, timeout=900, check=False)
    if run.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        output.unlink(missing_ok=True)
        raise RuntimeError("ffmpeg_render_failed")
    return {
        "status": "rendered_not_published",
        "video_path": str(output),
        "download_name": output.name,
        "format": "mp4",
        "resolution": "1080x1920",
        "audio_source": "uploaded_narration",
        "captions": False,
        "rights_review": "manual_evidence_supplied_not_independently_verified",
        "publishable": False,
        "publication_status": "not_scheduled",
        "file_size_bytes": output.stat().st_size,
    }
