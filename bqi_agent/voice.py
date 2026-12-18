from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf



def script_text(script: dict[str, Any]) -> str:
    """Flatten a long/short script into clean Vietnamese narration."""
    entries = script.get("sections") or script.get("beats") or []
    lines: list[str] = []
    for entry in entries:
        spoken = entry.get("narration") or entry.get("dialogue")
        if spoken:
            lines.append(" ".join(str(spoken).split()))
    return "\n".join(lines).strip()


def synthesize_text(
    text: str,
    model_path: str | Path,
    output_path: str | Path,
    executable: str = "piper",
    timeout: int = 300,
) -> Path:
    """Generate a WAV using a locally installed Piper CLI and a user-supplied voice model."""
    model = Path(model_path).expanduser()
    output = Path(output_path)
    if not text.strip():
        raise ValueError("Không có lời thoại để tạo giọng đọc.")
    if not model.is_file():
        raise FileNotFoundError(
            f"Không tìm thấy mô hình giọng đọc Piper: {model}. "
            "Hãy tải mô hình tiếng Việt từ nguồn có giấy phép phù hợp."
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        result = subprocess.run(
            [executable, "--model", str(model), "--output_file", str(output)],
            input=text.strip() + "\n",
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            "Không tìm thấy lệnh piper. Cài Piper TTS trước khi chạy tạo giọng đọc."
        ) from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "Piper không cung cấp chi tiết lỗi.").strip()
        raise RuntimeError(f"Piper TTS thất bại: {detail}")
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("Piper kết thúc nhưng không tạo được tệp WAV hợp lệ.")
    return output


def _validate_vieneu_voices(engine: Any, default_voice: str, mapping: dict[str, str]) -> None:
    """Fail before rendering when a configured speaker voice is not a real VieNeu preset ID."""
    try:
        presets = engine.list_preset_voices()
    except Exception as exc:
        raise RuntimeError(f"Không thể lấy danh sách preset giọng VieNeu: {exc}") from exc
    available = {
        str(item[1]).strip() if isinstance(item, (tuple, list)) and len(item) == 2 else str(item).strip()
        for item in presets
    }
    if not available:
        raise RuntimeError("VieNeu không trả về preset voice nào; không thể tạo giọng đọc an toàn.")
    requested = {"giọng mặc định": default_voice, **{f"nhân vật '{speaker}'": voice for speaker, voice in mapping.items()}}
    invalid = {label: name for label, name in requested.items() if name not in available}
    if invalid:
        details = "; ".join(f"{label}: '{name}'" for label, name in invalid.items())
        raise ValueError(
            f"Preset VieNeu không hợp lệ ({details}). Các voice ID hiện có: {', '.join(sorted(available))}"
        )


def synthesize_natural_text(
    text: str,
    output_path: str | Path,
    voice: str = "Thái Sơn",
) -> Path:
    """Generate natural Vietnamese narration with VieNeu-TTS v3 Turbo preset voices."""
    try:
        from vieneu import Vieneu
    except ImportError as exc:
        raise RuntimeError("VieNeu-TTS chưa được cài. Cài package 'vieneu>=3.3.0'.") from exc
    if not text.strip():
        raise ValueError("Không có lời thoại để tạo giọng đọc.")
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    engine = Vieneu()
    _validate_vieneu_voices(engine, voice, {})
    audio = engine.infer(text.strip(), voice=voice)
    engine.save(audio, str(output))
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("VieNeu-TTS kết thúc nhưng không tạo được WAV.")
    return output


def _speaker_voice_map(raw: str | None) -> dict[str, str]:
    if not raw:
        map_path = Path(os.environ.get("BQI_TTS_SPEAKER_MAP_PATH", "input/speaker_voice_map.json"))
        if map_path.is_file():
            try:
                raw = map_path.read_text(encoding="utf-8")
            except OSError as exc:
                raise ValueError(f"Không đọc được speaker voice map {map_path}: {exc}") from exc
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("BQI_TTS_SPEAKER_MAP_JSON phải là JSON object hợp lệ.") from exc
    if not isinstance(data, dict) or any(
        not str(k).strip() or not isinstance(v, str) or not v.strip()
        for k, v in data.items()
    ):
        raise ValueError("BQI_TTS_SPEAKER_MAP_JSON phải ánh xạ tên nhân vật sang tên giọng VieNeu.")
    return {str(k).strip(): str(v).strip() for k, v in data.items()}


def synthesize_natural_script(
    script: dict[str, Any],
    output_path: str | Path,
    default_voice: str = "Thái Sơn",
    speaker_voices: dict[str, str] | None = None,
    pause_ms: int = 180,
) -> tuple[Path, dict[str, Any]]:
    """Render each script segment with its mapped VieNeu voice, preserving speaker turns."""
    try:
        from vieneu import Vieneu
    except ImportError as exc:
        raise RuntimeError("VieNeu-TTS chưa được cài. Cài package 'vieneu>=3.3.0'.") from exc
    entries = script.get("sections") or script.get("beats") or []
    field = "narration" if script.get("sections") else "dialogue"
    if not entries:
        raise ValueError("Kịch bản không có phân đoạn lời thoại.")
    mapping = speaker_voices or {}
    engine = Vieneu()
    _validate_vieneu_voices(engine, default_voice, mapping)
    clips: list[np.ndarray] = []
    sample_rate = int(getattr(engine, "sample_rate", 48000))
    used_voices: dict[str, str] = {}
    unmapped_speakers: list[str] = []
    segment_timing: list[dict[str, Any]] = []
    total_frames = 0
    pause_frames = max(0, int(sample_rate * pause_ms / 1000))
    rendered_segments = 0
    speech_entries = [entry for entry in entries if " ".join(str(entry.get(field) or "").split())]
    timestamp_flags = [
        entry.get("start_seconds") is not None or entry.get("start") is not None
        for entry in speech_entries
    ]
    if any(timestamp_flags) and not all(timestamp_flags):
        raise ValueError("Kịch bản có timestamp nguồn không đồng nhất; cần căn thời gian cho tất cả phân đoạn.")
    timed_to_source = bool(timestamp_flags) and all(timestamp_flags)
    for entry in speech_entries:
        spoken = " ".join(str(entry.get(field) or "").split())
        speaker = str(entry.get("speaker") or "Người dẫn").strip()
        voice = mapping.get(speaker, default_voice)
        if speaker not in mapping and speaker not in unmapped_speakers:
            unmapped_speakers.append(speaker)
        audio = np.asarray(engine.infer(spoken, voice=voice), dtype=np.float32).reshape(-1)
        if audio.size == 0:
            raise RuntimeError(f"VieNeu tạo đoạn âm thanh rỗng cho nhân vật '{speaker}'.")
        if timed_to_source:
            cue_start = float(entry.get("start_seconds", entry.get("start")))
            cue_end = float(entry.get("end_seconds", entry.get("end")))
            if cue_start < 0 or cue_end <= cue_start:
                raise ValueError("Timestamp nguồn không hợp lệ trong kịch bản lồng tiếng.")
            target_start_frame = round(cue_start * sample_rate)
            if target_start_frame < total_frames:
                raise ValueError(
                    f"BLOCKED: lời thoại tiếng Việt của phân đoạn '{speaker}' chồng lên cue kế tiếp. "
                    "Cần biên tập lại câu dịch hoặc căn chỉnh thời gian thủ công; không tự chồng giọng."
                )
            silence_frames = target_start_frame - total_frames
            if silence_frames:
                clips.append(np.zeros(silence_frames, dtype=np.float32))
                total_frames += silence_frames
        elif clips and pause_frames:
            clips.append(np.zeros(pause_frames, dtype=np.float32))
            total_frames += pause_frames
        start_frame = total_frames
        clips.append(audio)
        total_frames += int(audio.size)
        segment_timing.append({
            "segment_index": rendered_segments + 1,
            "start": round(start_frame / sample_rate, 3),
            "end": round(total_frames / sample_rate, 3),
            "text": spoken,
            "speaker": speaker,
            "voice": voice,
        })
        used_voices[speaker] = voice
        rendered_segments += 1
    if not clips:
        raise ValueError("Không có lời thoại hợp lệ để tổng hợp.")
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(output), np.concatenate(clips), sample_rate, subtype="PCM_16")
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("VieNeu-TTS kết thúc nhưng không tạo được WAV.")
    report = {
        "mode": "speaker_mapped" if mapping else "single_default_voice",
        "sample_rate": sample_rate,
        "speaker_voice_map": used_voices,
        "unmapped_speakers_using_default_voice": unmapped_speakers,
        "pause_between_segments_ms": pause_ms,
        "segments_rendered": rendered_segments,
        "duration_seconds": round(total_frames / sample_rate, 3),
        "timing_mode": "source_transcript_timestamps" if timed_to_source else "sequential_measured_tts",
        "segment_timing": segment_timing,
    }
    return output, report



def _timestamp_srt(seconds: float) -> str:
    milliseconds = max(0, round(float(seconds) * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def write_voice_synced_srt(voice_report: dict[str, Any], output_path: str | Path) -> Path:
    """Write subtitle cues against measured TTS segment durations, not guessed scene lengths."""
    segments = voice_report.get("segment_timing")
    if not isinstance(segments, list) or not segments:
        raise ValueError("Voice report thiếu segment_timing; không thể căn phụ đề theo giọng đọc.")
    cues = []
    for index, segment in enumerate(segments, 1):
        start, end = float(segment["start"]), float(segment["end"])
        text = " ".join(str(segment.get("text") or "").split())
        if start < 0 or end <= start or not text:
            raise ValueError(f"Voice timing không hợp lệ tại cue {index}.")
        words = text.split()
        chunks = [" ".join(words[pos:pos + 9]) for pos in range(0, len(words), 9)]
        duration = end - start
        for chunk_index, chunk in enumerate(chunks):
            cue_start = start + duration * chunk_index / len(chunks)
            cue_end = start + duration * (chunk_index + 1) / len(chunks)
            cues.append(
                f"{len(cues) + 1}\n{_timestamp_srt(cue_start)} --> "
                f"{_timestamp_srt(cue_end)}\n{chunk}\n"
            )
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(cues), encoding="utf-8")
    return output



def synthesize_plan_item(
    plan_path: str | Path,
    rank: int,
    video_format: str,
    model_path: str | Path | None = None,
) -> Path:
    """Synthesize one selected plan item; update its manifest only after a real WAV exists."""
    if video_format not in {"long", "short"}:
        raise ValueError("Định dạng phải là 'long' hoặc 'short'.")
    plan_file = Path(plan_path)
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    idea = next((item for item in plan.get("ideas", []) if int(item["rank"]) == rank), None)
    if idea is None:
        raise ValueError(f"Không tìm thấy ý tưởng có rank={rank}.")
    key = "long_video" if video_format == "long" else "short_video"
    script = idea["scripts"][key]
    text = script_text(script)
    output_dir = plan_file.parent / "production"
    output_path = output_dir / f"idea-{rank:02d}-{video_format}-voice.wav"
    provider = os.environ.get("BQI_TTS_PROVIDER", "vieneu").casefold()
    if provider == "vieneu":
        voice_name = os.environ.get("BQI_TTS_VOICE", "Thái Sơn")
        try:
            speaker_map = _speaker_voice_map(os.environ.get("BQI_TTS_SPEAKER_MAP_JSON"))
            result, voice_report = synthesize_natural_script(
                script, output_path, default_voice=voice_name, speaker_voices=speaker_map
            )
            provider_label = f"VieNeu-TTS v3 Turbo ({voice_name}; speaker-aware)"
        except Exception as exc:
            # Never silently degrade character-mapped natural narration to a generic fallback.
            # A low-quality voice would violate the channel's production specification.
            raise RuntimeError(
                f"VieNeu TTS or character voice mapping failed; production is blocked instead of "
                f"using a generic fallback: {type(exc).__name__}: {exc}"
            ) from exc
    elif provider == "piper":
        selected_model = model_path or os.environ.get("PIPER_MODEL_PATH")
        if not selected_model:
            raise RuntimeError("Hãy đặt PIPER_MODEL_PATH để dùng Piper fallback.")
        result = synthesize_text(text, selected_model, output_path)
        provider_label = "Piper TTS fallback"
        voice_report = {
            "mode": "single_voice_piper",
            "segments_rendered": len(script.get("sections") or script.get("beats") or []),
            "speaker_voice_map": {},
            "note": "Piper applies one configured model to the complete narration; character-specific voice mapping is unavailable in this provider.",
        }
    else:
        raise ValueError("BQI_TTS_PROVIDER chỉ nhận 'vieneu' hoặc 'piper'.")
    # Replace estimated scene-based subtitles with cue timings measured from each
    # synthesized voice segment. This keeps subtitle boundaries tied to the actual WAV.
    if provider == "vieneu" and voice_report.get("segment_timing"):
        subtitle_path = output_dir / f"idea-{rank:02d}-{video_format}.srt"
        write_voice_synced_srt(voice_report, subtitle_path)
    manifest_path = output_dir / f"idea-{rank:02d}-{video_format}-manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["voice_status"] = "generated"
        manifest["voice_provider"] = provider_label
        manifest["voice_file"] = result.name
        manifest["voice_render"] = voice_report
        assets = list(manifest.get("asset_register") or [])
        attributions = list(manifest.get("attributions") or [])
        if provider == "vieneu":
            attribution = (
                "Giọng đọc: VieNeu-TTS v3 Turbo; model và preset voices Apache-2.0; "
                "dự án gốc https://github.com/pnnbao97/VieNeu-TTS; "
                "model card https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo"
            )
            assets.append({
                "path": result.name,
                "source": "VieNeu-TTS v3 Turbo preset voice",
                "license": "Apache-2.0",
                "attribution": attribution,
            })
            if attribution not in attributions:
                attributions.append(attribution)
        elif provider == "espeak":
            assets.append({
                "path": result.name,
                "source": "eSpeak NG Vietnamese fallback",
                "license": "GPL-3.0-or-later",
                "attribution": "Speech synthesized locally with eSpeak NG; fallback voice quality is lower and not approved for public release.",
            })
        elif "vais1000" in Path(selected_model).name.casefold():
            attribution = (
                "Giọng đọc: Piper vais1000 (mô hình thuộc rhasspy/piper-voices, giấy phép MIT); "
                "dữ liệu giọng nói Vais-1000 Vietnamese Speech Synthesis Corpus (CC BY 4.0): "
                "https://ieee-dataport.org/documents/vais-1000-vietnamese-speech-synthesis-corpus"
            )
            assets.append({
                "path": result.name,
                "source": "rhasspy/piper-voices vi_VN/vais1000/medium",
                "license": "MIT model; underlying Vais-1000 training corpus CC BY 4.0",
                "permission_verified": True,
                "attribution": attribution,
            })
            if attribution not in attributions:
                attributions.append(attribution)
        else:
            assets.append({
                "path": result.name,
                "source": f"Piper model: {Path(selected_model).name}",
                "license": "Chưa xác minh",
            })
        manifest["asset_register"] = assets
        manifest["attributions"] = attributions
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
