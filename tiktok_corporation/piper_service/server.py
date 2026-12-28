"""Authenticated, isolated Vietnamese Piper TTS microservice."""
from __future__ import annotations

import hmac
import io
import json
import logging
import os
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "models" / "vi_VN-csa-voice-piper-v3-medium.onnx"
MODEL_CONFIG = Path(str(MODEL_PATH) + ".json")
PORT = int(os.environ.get("PORT", "10000"))
MAX_TEXT_CHARS = 4000
MAX_REQUEST_BYTES = 20_000
MAX_OUTPUT_BYTES = 30 * 1024 * 1024
MAX_MEMORY_BYTES = 480 * 1024 * 1024
VOICE_NAMES = {
    0: "Ngọc Lan · Bắc · Nữ",
    1: "Minh Anh · Bắc · Nữ",
    2: "Quang Huy · Bắc · Nam",
    3: "Thu Hà · Bắc · Nữ",
    4: "Yến Nhi · Nam · Nữ",
}
LENGTH_SCALE = {0: 1.0, 1: 1.2, 2: 1.2, 3: 1.2, 4: 1.0}
VOICE = None
VOICE_LOCK = threading.Lock()
SYNTHESIS_LOCK = threading.Lock()
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
LOGGER = logging.getLogger("bqi.piper")
SELFTEST_RESULT = "not_run"


def memory_current_bytes():
    try:
        raw = Path("/sys/fs/cgroup/memory.current").read_text().strip()
        return int(raw) if raw.isdigit() else None
    except OSError:
        return None


def memory_limit_bytes():
    try:
        raw = Path("/sys/fs/cgroup/memory.max").read_text().strip()
        return int(raw) if raw.isdigit() else None
    except OSError:
        return None


def load_voice():
    global VOICE
    with VOICE_LOCK:
        if VOICE is None:
            if not MODEL_PATH.is_file() or not MODEL_CONFIG.is_file():
                raise RuntimeError("piper_model_assets_missing")
            from piper_tts import PiperVoice
            limit = memory_limit_bytes()
            if limit is None or limit < 500 * 1024 * 1024:
                raise RuntimeError("piper_memory_limit_unknown_or_low")
            VOICE = PiperVoice.load(str(MODEL_PATH), use_cuda=False)
            current = memory_current_bytes()
            if current is not None and current > MAX_MEMORY_BYTES:
                VOICE = None
                raise RuntimeError("piper_memory_guard_triggered")
        return VOICE


def synthesize_wav(text, speaker_id):
    clean_text = str(text or "").strip()
    if not clean_text or len(clean_text) > MAX_TEXT_CHARS:
        raise ValueError("tts_text_required_or_too_long")
    if isinstance(speaker_id, bool) or not isinstance(speaker_id, int) or speaker_id not in VOICE_NAMES:
        raise ValueError("piper_voice_not_allowed")
    from piper_tts import SynthesisConfig

    with SYNTHESIS_LOCK:
        voice = load_voice()
        output = io.BytesIO()
        with wave.open(output, "wb") as wav_file:
            voice.synthesize_wav(
                clean_text,
                wav_file,
                syn_config=SynthesisConfig(
                    speaker_id=speaker_id,
                    length_scale=LENGTH_SCALE[speaker_id],
                    noise_scale=0.667,
                    noise_w_scale=0.8,
                    sentence_silence=0.18,
                ),
            )
        audio = output.getvalue()
    with wave.open(io.BytesIO(audio), "rb") as wav_file:
        if wav_file.getnchannels() != 1 or wav_file.getsampwidth() != 2:
            raise RuntimeError("piper_wav_validation_failed")
        sample_rate = wav_file.getframerate()
        frames = wav_file.getnframes()
        if sample_rate != 22050 or frames <= 0:
            raise RuntimeError("piper_wav_validation_failed")
        duration = frames / sample_rate
    if len(audio) > MAX_OUTPUT_BYTES:
        raise RuntimeError("piper_audio_output_too_large")
    return audio, {
        "provider": "Piper v3 Vietnamese",
        "voice_id": speaker_id,
        "voice_name": VOICE_NAMES[speaker_id],
        "sample_rate": sample_rate,
        "channels": 1,
        "duration_seconds": round(duration, 2),
        "file_size_bytes": len(audio),
    }


def audio_response_headers(metadata):
    """Return only ASCII-safe, non-sensitive numeric WAV metadata headers."""
    return {
        "X-BQI-Voice-ID": str(int(metadata["voice_id"])),
        "X-BQI-Sample-Rate": str(int(metadata["sample_rate"])),
        "X-BQI-Duration-Seconds": format(float(metadata["duration_seconds"]), ".2f"),
        "X-BQI-File-Size-Bytes": str(int(metadata["file_size_bytes"])),
    }


class Handler(BaseHTTPRequestHandler):
    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self):
        self.send_response(200 if self.path in ("/", "/health") else 404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        if self.path not in ("/", "/health"):
            self.send_json(404, {"error": "not_found"})
            return
        self.send_json(200, {
            "service": "BQI.P11 Vietnamese Piper TTS",
            "status": "ok",
            "model_downloaded": MODEL_PATH.is_file() and MODEL_CONFIG.is_file(),
            "model_loaded": VOICE is not None,
            "memory_limit_bytes": memory_limit_bytes(),
            "memory_current_bytes": memory_current_bytes(),
            "auth_configured": bool(os.environ.get("BQI_PIPER_SERVICE_TOKEN")),
            "voices": [{"id": key, "name": value} for key, value in VOICE_NAMES.items()],
            "voice_cloning": False,
            "selftest_result": SELFTEST_RESULT,
        })

    def do_POST(self):
        if self.path != "/synthesize":
            self.send_json(404, {"error": "not_found"})
            return
        expected = os.environ.get("BQI_PIPER_SERVICE_TOKEN", "")
        supplied = self.headers.get("Authorization", "")
        if not expected or not hmac.compare_digest(supplied, "Bearer " + expected):
            self.send_json(401, {"error": "unauthorized"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length < 1 or length > MAX_REQUEST_BYTES:
            self.send_json(413, {"error": "request_size_invalid"})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("payload_invalid")
            audio, metadata = synthesize_wav(payload.get("text"), payload.get("speaker_id", 0))
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            self.send_json(400, {"error": str(exc) or "request_invalid"})
            return
        except RuntimeError as exc:
            code = 503 if str(exc).startswith("piper_") else 500
            self.send_json(code, {"error": str(exc)})
            return
        except Exception:
            LOGGER.exception("piper_synthesis_failed")
            self.send_json(500, {"error": "piper_synthesis_failed"})
            return
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(audio)))
        for key, value in audio_response_headers(metadata).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(audio)

    def log_message(self, fmt, *args):
        LOGGER.info("http %s %s", self.address_string(), fmt % args)


if __name__ == "__main__":
    if os.environ.get("BQI_PIPER_SELFTEST_ON_START", "").strip().lower() in {"1", "true", "yes"}:
        try:
            sample, details = synthesize_wav("Xin chào, đây là kiểm tra giọng đọc tiếng Việt của BQI.P11.", 4)
            SELFTEST_RESULT = "passed"
            LOGGER.info(
                "PIPER_SELFTEST_PASS voice=%s duration_seconds=%s output_bytes=%s memory_current_bytes=%s",
                details["voice_name"], details["duration_seconds"], len(sample), memory_current_bytes()
            )
        except Exception as exc:
            SELFTEST_RESULT = "failed"
            LOGGER.exception("PIPER_SELFTEST_FAILED reason=%s", str(exc))
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
