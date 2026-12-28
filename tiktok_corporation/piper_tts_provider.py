"""Authenticated HTTP adapter for the isolated BQI Vietnamese Piper service."""
from __future__ import annotations

import io
import json
import os
import re
import urllib.error
import urllib.request
import wave
from pathlib import Path
from urllib.parse import urlparse

VOICE_NAMES = {
    0: "Ngọc Lan · Bắc · Nữ",
    1: "Minh Anh · Bắc · Nữ",
    2: "Quang Huy · Bắc · Nam",
    3: "Thu Hà · Bắc · Nữ",
    4: "Yến Nhi · Nam · Nữ",
}
MAX_TEXT_CHARS = 4000
MAX_AUDIO_BYTES = 30 * 1024 * 1024


def status():
    endpoint = os.environ.get("BQI_PIPER_TTS_URL", "").strip().rstrip("/")
    token = os.environ.get("BQI_PIPER_TTS_TOKEN", "")
    parsed = urlparse(endpoint)
    configured = bool(parsed.scheme == "https" and parsed.hostname and token)
    return {
        "configured": configured,
        "provider": "Piper v3 Vietnamese",
        "endpoint_host": parsed.hostname if configured else None,
        "token_present": bool(token),
        "voice_count": len(VOICE_NAMES),
        "voice_cloning": False,
        "first_request_may_cold_start": True,
    }


def synthesize_piper(text, job_id, speaker_id=0, media_root="/tmp/bqi_media"):
    clean_text = str(text or "").strip()
    if not clean_text or len(clean_text) > MAX_TEXT_CHARS:
        raise ValueError("tts_text_required_or_too_long")
    if not re.fullmatch(r"[a-f0-9]{12}", str(job_id or "")):
        raise ValueError("invalid_tts_job_id")
    if isinstance(speaker_id, bool) or not isinstance(speaker_id, int) or speaker_id not in VOICE_NAMES:
        raise ValueError("piper_voice_not_allowed")

    config = status()
    endpoint = os.environ.get("BQI_PIPER_TTS_URL", "").strip().rstrip("/")
    token = os.environ.get("BQI_PIPER_TTS_TOKEN", "")
    if not config["configured"]:
        raise RuntimeError("piper_tts_service_not_configured")

    body = json.dumps({"text": clean_text, "speaker_id": speaker_id}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        endpoint + "/synthesize",
        data=body,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=240) as response:
            if response.status != 200 or response.headers.get("Content-Type", "").split(";")[0].strip().lower() != "audio/wav":
                raise RuntimeError("piper_tts_service_unavailable")
            audio = response.read(MAX_AUDIO_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise RuntimeError("piper_tts_service_auth_failed") from exc
        raise RuntimeError("piper_tts_service_unavailable") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError("piper_tts_service_unavailable") from exc

    if not audio or len(audio) > MAX_AUDIO_BYTES:
        raise RuntimeError("piper_tts_audio_invalid")
    try:
        with wave.open(io.BytesIO(audio), "rb") as wav_file:
            channels = wav_file.getnchannels()
            sample_rate = wav_file.getframerate()
            sample_width = wav_file.getsampwidth()
            frames = wav_file.getnframes()
            if channels != 1 or sample_rate != 22050 or sample_width != 2 or frames <= 0:
                raise RuntimeError("piper_tts_audio_invalid")
            duration = frames / sample_rate
    except (wave.Error, EOFError) as exc:
        raise RuntimeError("piper_tts_audio_invalid") from exc

    root = Path(media_root).resolve()
    output_dir = (root / "tts").resolve()
    if root not in output_dir.parents:
        raise ValueError("invalid_tts_output_directory")
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / (str(job_id) + ".wav")
    output.write_bytes(audio)
    return {
        "status": "audio_generated_remote",
        "provider": "Piper v3 Vietnamese",
        "voice_id": speaker_id,
        "voice_name": VOICE_NAMES[speaker_id],
        "sample_rate": sample_rate,
        "channels": channels,
        "duration_seconds": round(duration, 2),
        "file_size_bytes": len(audio),
        "audio_path": str(output),
        "publishable": False,
        "publication_status": "not_scheduled",
        "note": "Giọng tổng hợp dựng sẵn; phải nghe kiểm tra và QC trước khi sử dụng.",
    }
