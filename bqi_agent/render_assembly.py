from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from .render import _probe_duration, _scaled_srt


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def render_footage_assembly(
    plan_path: str | Path,
    output_path: str | Path | None = None,
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
) -> Path:
    """Assemble explicitly selected real-footage ranges; never invent or loop source frames."""
    plan_file = Path(plan_path).resolve()
    plan: dict[str, Any] = json.loads(plan_file.read_text(encoding="utf-8"))
    if plan.get("version") != 1:
        raise ValueError("Edit plan version must be 1.")
    video_format = plan.get("video_format")
    if video_format not in {"long", "short"}:
        raise ValueError("video_format must be long or short.")
    segments = plan.get("segments")
    if not isinstance(segments, list) or not segments:
        raise ValueError("Edit plan needs at least one explicitly selected footage segment.")

    workspace = plan_file.parent.resolve()

    def resolve_input(value: str, label: str) -> Path:
        candidate = Path(value)
        if candidate.is_absolute():
            raise ValueError(f"{label} must be a relative path inside the edit-plan folder.")
        resolved = (workspace / candidate).resolve()
        try:
            resolved.relative_to(workspace)
        except ValueError as exc:
            raise ValueError(f"{label} escapes the edit-plan folder.") from exc
        if not resolved.is_file() or resolved.stat().st_size == 0:
            raise FileNotFoundError(f"Missing required input: {resolved}")
        return resolved

    voice = resolve_input(str(plan["voiceover"]), "voiceover")
    subtitles = resolve_input(str(plan["subtitles"]), "subtitles")

    prepared: list[tuple[Path, float, float]] = []
    source_hashes: list[str] = []
    total_duration = 0.0
    for index, item in enumerate(segments, 1):
        source = resolve_input(str(item["source"]), f"segment {index} source")
        expected_hash = str(item.get("sha256", "")).lower()
        actual_hash = _sha256(source)
        if not re.fullmatch(r"[0-9a-f]{64}", expected_hash) or actual_hash != expected_hash:
            raise ValueError(f"Segment {index}: source SHA-256 missing, malformed, or mismatched.")
        start = float(item["in_seconds"])
        end = float(item["out_seconds"])
        duration = _probe_duration(source, ffprobe)
        if start < 0 or end <= start or end > duration + 0.05:
            raise ValueError(f"Segment {index}: invalid trim range {start:.3f}-{end:.3f}s for {duration:.3f}s source.")
        prepared.append((source, start, end))
        source_hashes.append(actual_hash)
        total_duration += end - start

    voice_duration = _probe_duration(voice, ffprobe)
    if abs(voice_duration - total_duration) > float(plan.get("audio_tolerance_seconds", 1.5)):
        raise ValueError(
            f"Voiceover duration ({voice_duration:.2f}s) does not match selected footage "
            f"({total_duration:.2f}s). Revise edit points or narration; footage will not be looped."
        )

    subtitle_text = subtitles.read_text(encoding="utf-8")
    import re
    stamps = re.findall(r"(\d{2}):(\d{2}):(\d{2}),(\d{3})", subtitle_text)
    if not stamps:
        raise ValueError("Subtitle file has no valid timestamps.")
    last_ms = max((((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)) for h, m, s, ms in stamps)
    if last_ms > (total_duration + 1.5) * 1000:
        raise ValueError("Subtitle timeline exceeds assembled footage duration.")
    synced_subtitles = plan_file.parent / (plan_file.stem + ".synced.srt")
    _scaled_srt(subtitles, synced_subtitles, total_duration / max(last_ms / 1000.0, 0.001))

    width, height = (1920, 1080) if video_format == "long" else (1080, 1920)
    command: list[str] = [ffmpeg, "-y"]
    for source, _, _ in prepared:
        command += ["-i", str(source)]
    voice_index = len(prepared)
    command += ["-i", str(voice)]
    subtitle_index = voice_index + 1
    command += ["-i", str(synced_subtitles)]

    filters: list[str] = []
    labels: list[str] = []
    for index, (_, start, end) in enumerate(prepared):
        label = f"clip{index}"
        filters.append(
            f"[{index}:v:0]trim=start={start:.6f}:end={end:.6f},"
            f"setpts=PTS-STARTPTS,scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,"
            f"fps=25,setsar=1,format=yuv420p[{label}]"
        )
        labels.append(f"[{label}]")
    filters.append("".join(labels) + f"concat=n={len(prepared)}:v=1:a=0[vout]")
    output = Path(output_path).resolve() if output_path else (plan_file.parent / f"{plan_file.stem}.preview.mp4")
    protected_inputs = {source.resolve() for source, _, _ in prepared} | {voice.resolve(), subtitles.resolve()}
    if output in protected_inputs:
        raise ValueError("Output path must not overwrite source footage, voiceover, or subtitles.")
    if output == synced_subtitles.resolve():
        raise ValueError("Output path conflicts with the generated synchronized subtitle file.")
    output.parent.mkdir(parents=True, exist_ok=True)
    command += [
        "-filter_complex", ";".join(filters), "-map", "[vout]",
        "-map", f"{voice_index}:a:0", "-map", f"{subtitle_index}:0",
        "-t", f"{total_duration:.3f}", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-c:s", "mov_text", "-shortest", "-movflags", "+faststart", str(output),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=1800, check=False)
    if result.returncode or not output.is_file() or output.stat().st_size == 0:
        detail = (result.stderr or result.stdout or "FFmpeg render failed")[-3000:]
        raise RuntimeError(f"Footage assembly failed: {detail}")

    report = {
        "status": "internal_preview_rendered",
        "publishable": False,
        "publishing_status": "disabled",
        "video_format": video_format,
        "output": str(output),
        "source_sha256": sorted(set(source_hashes)),
        "segments": [
            {"source": str(source), "in_seconds": start, "out_seconds": end}
            for source, start, end in prepared
        ],
        "total_footage_seconds": round(total_duration, 3),
        "voiceover_seconds": round(voice_duration, 3),
        "source_origin": plan.get("source_origin", "unknown"),
        "reuse_rights_status": plan.get("reuse_rights_status", "unknown"),
        "human_review_status": plan.get("human_review_status", "pending"),
        "synthetic_scenes_used": False,
    }
    output.with_suffix(".render-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return output
