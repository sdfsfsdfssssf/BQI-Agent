"""Optional DongLao-TTS GGUF adapter using the upstream documented C++ API."""
import os
import re
import struct
import sys
import threading
import wave
from pathlib import Path

_ENGINE = None
_VOICE = None
_ENGINE_LOCK = threading.Lock()
MODEL_REPO = "DongLao/DongLao-TTS-v1-q8_0-gguf"


def _load_engine():
    global _ENGINE, _VOICE
    if _ENGINE is not None:
        return _ENGINE, _VOICE
    with _ENGINE_LOCK:
        if _ENGINE is not None:
            return _ENGINE, _VOICE
        if os.environ.get("BQI_DONGLAO_ENABLED", "").strip().lower() not in {"1", "true", "yes"}:
            raise RuntimeError("donglao_tts_disabled")

        cache = Path(os.environ.get("BQI_DONGLAO_CACHE", "/tmp/bqi_tts/hf")).resolve()
        cache.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("HF_HOME", str(cache))
        tools_dir = Path(os.environ.get(
            "BQI_DONGLAO_CPP_TOOLS",
            str(Path(__file__).resolve().parent / "donglao-tts" / "cpp" / "tools"),
        )).resolve()
        if not (tools_dir / "dtts_py.py").is_file():
            raise RuntimeError("donglao_cpp_tools_not_installed")
        if str(tools_dir) not in sys.path:
            sys.path.insert(0, str(tools_dir))

        try:
            from donglaotts.hub import snapshot_download
            from donglaotts.voices import load_builtin
            from dtts_py import CppTTS
        except ImportError as exc:
            raise RuntimeError("donglao_python_runtime_not_installed") from exc

        cpp_root = tools_dir.parent
        library = Path(os.environ.get(
            "BQI_DONGLAO_LIBRARY", str(cpp_root / "build-native" / "libdtts_c.so")
        )).resolve()
        if not library.is_file():
            raise RuntimeError("donglao_native_library_not_installed")

        try:
            model_dir = Path(snapshot_download(MODEL_REPO)).resolve()
            model_path = model_dir / "student-q8_0.gguf"
            vocab_path = model_dir / "phonemes.json"
            if not model_path.is_file() or not vocab_path.is_file():
                raise RuntimeError("donglao_model_files_missing")
            engine = CppTTS(str(model_path), lib=str(library), vocab=str(vocab_path))
            voice = load_builtin(os.environ.get("BQI_DONGLAO_VOICE", "bich-tinh"))
        except Exception as exc:
            if isinstance(exc, RuntimeError) and str(exc).startswith("donglao_"):
                raise
            raise RuntimeError("donglao_model_initialization_failed") from exc
        _ENGINE, _VOICE = engine, voice
    return _ENGINE, _VOICE


def _to_mono_float_list(waveform):
    values = waveform.tolist() if hasattr(waveform, "tolist") else waveform
    if not isinstance(values, (list, tuple)) or not values:
        raise RuntimeError("donglao_audio_result_invalid")
    if isinstance(values[0], (list, tuple)):
        # Handle [channels, samples] or [samples, channels] without NumPy.
        if len(values) <= 2:
            channels = values
            length = min(len(ch) for ch in channels)
            values = [sum(float(ch[i]) for ch in channels) / len(channels) for i in range(length)]
        elif len(values[0]) <= 2:
            values = [sum(float(v) for v in frame) / len(frame) for frame in values]
        else:
            raise RuntimeError("donglao_audio_shape_invalid")
    output = []
    for value in values:
        sample = float(value)
        if not (-1.0 <= sample <= 1.0):
            sample = max(-1.0, min(1.0, sample))
        output.append(int(round(sample * 32767)))
    if not output:
        raise RuntimeError("donglao_empty_audio")
    return output


def synthesize_donglao(text, job_id, voice_id=None, media_root="/tmp/bqi_media"):
    text = str(text or "").strip()
    if not text or len(text) > 5000:
        raise ValueError("tts_text_required_or_too_long")
    if not re.fullmatch(r"[a-f0-9]{12}", str(job_id or "")):
        raise ValueError("invalid_tts_job_id")
    voice_name = str(voice_id or os.environ.get("BQI_DONGLAO_VOICE", "bich-tinh")).strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,63}", voice_name):
        raise ValueError("invalid_donglao_voice_id")
    configured_voice = os.environ.get("BQI_DONGLAO_VOICE", "bich-tinh").strip()
    if voice_id and voice_name != configured_voice:
        raise ValueError("donglao_voice_not_preloaded")

    root = Path(media_root).resolve()
    output_dir = (root / "tts").resolve()
    if root not in output_dir.parents:
        raise ValueError("invalid_tts_output_directory")
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / (str(job_id) + ".wav")

    engine, voice = _load_engine()
    try:
        waveform, _info = engine.synthesize(text, voice, seed=0)
        sample_rate = int(getattr(engine, "sample_rate", 0) or 0)
        if sample_rate != 24000:
            raise RuntimeError("donglao_sample_rate_invalid")
        samples = _to_mono_float_list(waveform)
        with wave.open(str(output), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            wav.writeframes(struct.pack("<" + "h" * len(samples), *samples))
    except Exception as exc:
        output.unlink(missing_ok=True)
        if isinstance(exc, RuntimeError) and str(exc).startswith("donglao_"):
            raise
        raise RuntimeError("donglao_synthesis_failed") from exc

    try:
        with wave.open(str(output), "rb") as wav:
            if wav.getnchannels() != 1 or wav.getframerate() != 24000 or wav.getnframes() <= 0:
                raise ValueError("donglao_wav_format_invalid")
            actual_duration = wav.getnframes() / wav.getframerate()
    except (wave.Error, EOFError, ValueError) as exc:
        output.unlink(missing_ok=True)
        raise RuntimeError("donglao_wav_invalid") from exc

    return {
        "status": "audio_generated_local",
        "audio_path": str(output),
        "voice_id": voice_name,
        "sample_rate": 24000,
        "duration_seconds": round(actual_duration, 2),
        "file_size_bytes": output.stat().st_size,
        "publishable": False,
        "publication_status": "not_scheduled",
        "note": "Giọng tổng hợp DongLao; cần nghe kiểm tra và xác nhận quyền sử dụng giọng trước khi dùng thương mại.",
    }
