from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from .render import _probe_duration, _scaled_srt


def _run(args: list[str], timeout: int = 1200) -> None:
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    except FileNotFoundError as exc:
        raise RuntimeError("Không tìm thấy FFmpeg. Hãy cài FFmpeg và thêm vào PATH.") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout or "FFmpeg failed").strip()
        raise RuntimeError(f"FFmpeg stock-footage render failed: {detail[-2500:]}")


def render_stock_preview(
    plan_path: str | Path,
    rank: int,
    video_format: str,
    voice_path: str | Path,
    ffmpeg: str = "ffmpeg",
) -> Path:
    """Render real licensed-library footage with voice-over and subtitles."""
    if video_format not in {"long", "short"}:
        raise ValueError("video_format must be long or short")
    plan_file = Path(plan_path)
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    idea = next((x for x in plan.get("ideas", []) if int(x.get("rank", 0)) == rank), None)
    if not idea:
        raise ValueError(f"Missing idea rank={rank}")
    key = "long_video" if video_format == "long" else "short_video"
    script = idea["scripts"][key]
    scenes = script.get("sections") if video_format == "long" else script.get("beats")
    if not scenes:
        raise ValueError("Script has no scenes to render")
    folder = plan_file.parent / "production" / f"idea-{rank:02d}-{video_format}"
    # create_stock_footage_package writes stock-footage-manifest.json. Keep
    # compatibility with older manually assembled visuals-manifest packages.
    manifest_path = folder / "stock-footage-manifest.json"
    if not manifest_path.is_file():
        manifest_path = folder / "visuals-manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError("Missing stock-footage-manifest.json; create a stock footage package first.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assets = manifest.get("assets") or []
    if manifest.get("asset_origin") != "licensed_stock_video_api":
        raise ValueError("Manifest is not a real stock-video manifest")
    if len(assets) != len(scenes) or manifest.get("downloaded_count") != len(scenes):
        raise ValueError("Insufficient real footage: one licensed clip is required for every scene")
    if not all(a.get("provider") == "Pixabay" and a.get("license") == "Pixabay Content License" for a in assets):
        raise ValueError("Unknown footage provider or license")
    voice = Path(voice_path)
    if not voice.is_file():
        raise FileNotFoundError(f"Voice-over file not found: {voice}")
    srt = plan_file.parent / "production" / f"idea-{rank:02d}-{video_format}.srt"
    if not srt.is_file():
        raise FileNotFoundError(f"Subtitle file not found: {srt}")
    width, height = (1920, 1080) if video_format == "long" else (1080, 1920)
    durations = []
    for scene in scenes:
        start, end = scene["time"].replace("–", "-").split("-", 1)
        def secs(v: str) -> int:
            m, s = v.strip().split(":")
            return int(m) * 60 + int(s)
        durations.append(max(1, secs(end) - secs(start)))
    total = sum(durations)
    voice_duration = _probe_duration(voice)
    scale = voice_duration / total
    durations = [duration * scale for duration in durations]
    synced_srt = folder / f"preview-{video_format}.srt"
    _scaled_srt(srt, synced_srt, scale)
    args = ["-y"]
    for asset, duration in zip(assets, durations):
        clip = Path(asset["local_path"])
        if not clip.is_file():
            raise FileNotFoundError(f"Missing downloaded footage: {clip}")
        args += ["-stream_loop", "-1", "-t", str(duration), "-i", str(clip)]
    voice_index = len(assets)
    args += ["-i", str(voice)]
    subtitle_index = voice_index + 1
    args += ["-i", str(synced_srt)]
    filters = []
    labels = []
    for i, duration in enumerate(durations):
        label = f"v{i}"
        filters.append(
            f"[{i}:v]trim=duration={duration},setpts=PTS-STARTPTS,"
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},fps=25,setsar=1,format=yuv420p[{label}]"
        )
        labels.append(f"[{label}]")
    filters.append("".join(labels) + f"concat=n={len(assets)}:v=1:a=0[vout]")
    args += ["-filter_complex", ";".join(filters), "-map", "[vout]",
             "-map", f"{voice_index}:a:0", "-map", f"{subtitle_index}:0",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
             "-c:s", "mov_text", "-shortest", "-movflags", "+faststart"]
    output = folder / f"preview-{video_format}.mp4"
    args.append(str(output))
    _run([ffmpeg, *args])
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("FFmpeg did not create a non-empty MP4")

    production_manifest_path = plan_file.parent / "production" / f"idea-{rank:02d}-{video_format}-manifest.json"
    if production_manifest_path.is_file():
        production_manifest = json.loads(production_manifest_path.read_text(encoding="utf-8"))
        production_manifest["render_status"] = "stock_footage_preview_rendered_not_publishable"
        production_manifest["preview_file"] = str(output)
        production_manifest["audio_included"] = True
        production_manifest["subtitle_sidecar"] = str(synced_srt)
        production_manifest["voice_file"] = str(voice)
        production_manifest["nominal_script_duration_seconds"] = total
        production_manifest["rendered_audio_duration_seconds"] = voice_duration
        production_manifest["scene_timing_scale"] = scale
        production_manifest["timing_sync_mode"] = "voice_duration_scaled"
        production_manifest["publishing_status"] = "disabled"
        production_manifest_path.write_text(
            json.dumps(production_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    report = {
        "render_status": "real_stock_footage_preview_created_not_publishable",
        "render_style": "Pixabay real stock footage + voice-over + embedded subtitles",
        "footage_count": len(assets),
        "voice_duration_seconds": voice_duration,
        "scene_timing_scale": scale,
        "subtitle_file": str(synced_srt),
        "voice_file": str(voice),
        "video_file": str(output),
        "copyright_confirmation": "disabled_by_owner_configuration",
        "publishable": False,
    }
    (folder / "stock-render-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return output
