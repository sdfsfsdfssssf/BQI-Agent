"""Optional VieNeu-TTS v3 Turbo adapter. CPU/ONNX only; preset voices only."""
from __future__ import annotations

import os
import re
import threading
import wave
from pathlib import Path

MODEL_VERSION = "3.7.1"
DEFAULT_VOICE = "Kim Thanh"
ALLOWED_VOICES = {
    "Anh Khôi", "Đoan Trang", "Mai Anh", "Ngọc Trân", "Minh Quân",
    "Quang Sơn", "Minh Đức", "Mạnh Dũng", "Kim Thanh", "Minh Triết",
    "Ngọc Huyền", "Mỹ Duyên", "Ngọc Linh", "Thái Sơn", "Phạm Tuyên",
    "Thùy Dung", "Quỳnh Anh", "Thục Đoan", "Thanh Bình", "Đức Trí", "Trúc Ly", "Xuân Vĩnh", "Adam",
}
_ENGINE = None
_ENGINE_LOCK = threading.Lock()
_SYNTHESIS_LOCK = threading.Lock()


def _engine():
    global _ENGINE
    if os.environ.get("BQI_VIENEU_ENABLED", "").strip().lower() not in {"1", "true", "yes"}:
        raise RuntimeError("vieneu_tts_disabled")
    try:
        import importlib.metadata
        import vieneu
    except ImportError as exc:
        raise RuntimeError("vieneu_sdk_not_installed") from exc
    try:
        version = importlib.metadata.version("vieneu")
    except importlib.metadata.PackageNotFoundError:
        version = "unknown"
    if version != MODEL_VERSION:
        raise RuntimeError("vieneu_sdk_version_mismatch")
    with _ENGINE_LOCK:
        if _ENGINE is None:
            try:
                _ENGINE = vieneu.Vieneu()
            except Exception as exc:
                raise RuntimeError("vieneu_model_initialization_failed") from exc
    return _ENGINE


def _memory_limit_bytes():
    try:
        raw_limit = Path("/sys/fs/cgroup/memory.max").read_text().strip()
        return int(raw_limit) if raw_limit.isdigit() else None
    except OSError:
        return None


def synthesize_vieneu(text, job_id, voice_id=DEFAULT_VOICE, media_root="/tmp/bqi_media"):
    if os.environ.get("BQI_VIENEU_ENABLED", "").strip().lower() not in {"1", "true", "yes"}:
        raise RuntimeError("vieneu_tts_disabled")
    text = str(text or "").strip()
    if not text or len(text) > 5000:
        raise ValueError("tts_text_required_or_too_long")
    if not re.fullmatch(r"[a-f0-9]{12}", str(job_id or "")):
        raise ValueError("invalid_tts_job_id")
    voice = str(voice_id or DEFAULT_VOICE).strip()
    if voice not in ALLOWED_VOICES:
        raise ValueError("vieneu_voice_not_allowed")
    minimum_memory = int(os.environ.get("BQI_VIENEU_MIN_MEMORY_BYTES", str(2 * 1024 * 1024 * 1024)))
    memory_limit = _memory_limit_bytes()
    if memory_limit is not None and memory_limit < minimum_memory:
        raise RuntimeError("vieneu_memory_below_safe_minimum")

    root = Path(media_root).resolve()
    output_dir = (root / "tts").resolve()
    if root not in output_dir.parents:
        raise ValueError("invalid_tts_output_directory")
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / (str(job_id) + ".wav")
    engine = _engine()
    try:
        with _SYNTHESIS_LOCK:
            audio = engine.infer(text, voice=voice)
            engine.save(audio, str(output))
        with wave.open(str(output), "rb") as wav:
            channels = wav.getnchannels()
            sample_rate = wav.getframerate()
            frames = wav.getnframes()
            if channels < 1 or sample_rate != 48000 or frames <= 0 or wav.getsampwidth() not in (2, 3, 4):
                raise RuntimeError("vieneu_wav_validation_failed")
            duration = frames / sample_rate
    except Exception as exc:
        output.unlink(missing_ok=True)
        if isinstance(exc, RuntimeError) and str(exc).startswith("vieneu_"):
            raise
        raise RuntimeError("vieneu_synthesis_failed") from exc
    return {
        "status": "audio_generated_local",
        "provider": "VieNeu-TTS v3 Turbo",
        "sdk_version": MODEL_VERSION,
        "voice_id": voice,
        "sample_rate": 48000,
        "channels": channels,
        "duration_seconds": round(duration, 2),
        "file_size_bytes": output.stat().st_size,
        "audio_path": str(output),
        "publishable": False,
        "publication_status": "not_scheduled",
        "note": "Âm thanh tạo bằng giọng dựng sẵn; cần nghe kiểm tra, biên tập và QC trước khi sử dụng.",
    }
