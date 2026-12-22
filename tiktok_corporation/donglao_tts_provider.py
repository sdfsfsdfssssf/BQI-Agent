"""Optional local DongLao-TTS Rust/GGUF adapter; no cloud TTS API."""
import os
import re
import threading
import wave
from pathlib import Path

_ENGINE = None
_ENGINE_LOCK = threading.Lock()


def _load_engine():
    global _ENGINE
    if _ENGINE is not None:
        return _ENGINE
    with _ENGINE_LOCK:
        if _ENGINE is not None:
            return _ENGINE
        if os.environ.get("BQI_DONGLAO_ENABLED", "").strip().lower() not in {"1", "true", "yes"}:
            raise RuntimeError("donglao_tts_disabled")
        cache = Path(os.environ.get("BQI_DONGLAO_CACHE", "/tmp/bqi_tts/hf")).resolve()
        cache.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("HF_HOME", str(cache))
        try:
            from donglaotts_rs import RustTTS
        except ImportError as exc:
            raise RuntimeError("donglao_rust_runtime_not_installed") from exc
        precision = os.environ.get("BQI_DONGLAO_PRECISION", "q8_0").strip().lower()
        if precision not in {"q8_0", "f16"}:
            raise ValueError("unsupported_donglao_precision")
        try:
            _ENGINE = RustTTS.from_pretrained(precision=precision)
        except Exception as exc:
            raise RuntimeError("donglao_model_load_failed") from exc
    return _ENGINE


def synthesize_donglao(text, job_id, voice_id=None, media_root="/tmp/bqi_media"):
    text = str(text or "").strip()
    if not text or len(text) > 5000:
        raise ValueError("tts_text_required_or_too_long")
    if not re.fullmatch(r"[a-f0-9]{12}", str(job_id or "")):
        raise ValueError("invalid_tts_job_id")
    voice = str(voice_id or os.environ.get("BQI_DONGLAO_VOICE", "bich-tinh")).strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,63}", voice):
        raise ValueError("invalid_donglao_voice_id")
    root = Path(media_root).resolve()
    output_dir = (root / "tts").resolve()
    if root not in output_dir.parents:
        raise ValueError("invalid_tts_output_directory")
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / (str(job_id) + ".wav")
    engine = _load_engine()
    try:
        result = engine.synthesize(text, voice, seed=0)
        audio = getattr(result, "audio", None)
        sample_rate = int(getattr(result, "sample_rate", 0) or 0)
        duration = float(getattr(result, "duration", 0) or 0)
        if audio is None or sample_rate != 24000 or duration <= 0:
            raise RuntimeError("donglao_audio_result_invalid")
        result.save(str(output))
    except Exception as exc:
        output.unlink(missing_ok=True)
        if isinstance(exc, RuntimeError) and str(exc) == "donglao_audio_result_invalid":
            raise
        raise RuntimeError("donglao_synthesis_failed") from exc
    if not output.is_file() or output.stat().st_size <= 44:
        output.unlink(missing_ok=True)
        raise RuntimeError("donglao_wav_not_created")
    try:
        with wave.open(str(output), "rb") as wav:
            if wav.getnchannels() != 1 or wav.getframerate() != 24000 or wav.getnframes() <= 0:
                raise ValueError("donglao_wav_format_invalid")
            actual_duration = wav.getnframes() / wav.getframerate()
    except (wave.Error, EOFError) as exc:
        output.unlink(missing_ok=True)
        raise RuntimeError("donglao_wav_invalid") from exc
    return {
        "status": "audio_generated_local",
        "audio_path": str(output),
        "voice_id": voice,
        "sample_rate": 24000,
        "duration_seconds": round(actual_duration, 2),
        "file_size_bytes": output.stat().st_size,
        "publishable": False,
        "publication_status": "not_scheduled",
        "note": "Giọng tổng hợp DongLao; cần nghe kiểm tra và xác nhận quyền sử dụng giọng trước khi dùng thương mại.",
    }
