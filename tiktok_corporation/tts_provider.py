"""Optional local ViPocket-TTS adapter. No network access, downloads, or paid APIs."""
import json
import os
import shutil
import subprocess
from pathlib import Path


def synthesize_vipocket(text, job_id, media_root="/tmp/bqi_media"):
    """Generate a WAV only when all local model/runtime assets are already installed."""
    text = str(text or "").strip()
    if not text or len(text) > 5000:
        raise ValueError("tts_text_required_or_too_long")
    if not str(job_id).isalnum() or len(str(job_id)) > 40:
        raise ValueError("invalid_job_id")

    root = Path(media_root).resolve()
    output_dir = (root / "tts").resolve()
    if root not in output_dir.parents:
        raise ValueError("invalid_tts_output_directory")
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / (str(job_id) + ".wav")

    binary = os.environ.get("BQI_PHONEMIZER_BIN") or shutil.which("vipocket-phonemizer")
    dictionary = Path(os.environ.get("BQI_TTS_DICT", "/tmp/bqi_tts/sea_g2p.bin"))
    model = Path(os.environ.get("BQI_TTS_MODEL", "/tmp/bqi_tts/vipocket_tts_v1_fp16.onnx"))
    if not binary or not Path(binary).is_file():
        raise RuntimeError("vipocket_phonemizer_not_installed")
    if not dictionary.is_file():
        raise RuntimeError("vipocket_dictionary_not_installed")
    if not model.is_file():
        raise RuntimeError("vipocket_model_not_installed")

    try:
        import numpy as np
        import onnxruntime as ort
        import soundfile as sf
    except ImportError as exc:
        raise RuntimeError("vipocket_python_runtime_incomplete") from exc

    command = [str(binary), "--dict", str(dictionary), "--text", text]
    result = subprocess.run(command, capture_output=True, text=True, timeout=45, check=False)
    if result.returncode:
        raise RuntimeError("vipocket_phonemizer_failed")
    try:
        frontend = json.loads(result.stdout)
        chunks = frontend.get("chunks", [])
    except (TypeError, json.JSONDecodeError) as exc:
        raise RuntimeError("vipocket_phonemizer_invalid_output") from exc
    if not chunks:
        raise RuntimeError("vipocket_no_phoneme_chunks")

    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
    input_names = {item.name for item in session.get_inputs()}
    output_names = {item.name for item in session.get_outputs()}
    required_inputs = {"input", "input_lengths", "scales"}
    if not required_inputs.issubset(input_names) or "output" not in output_names:
        raise RuntimeError("vipocket_onnx_io_schema_mismatch")

    audio_parts = []
    for chunk in chunks:
        tokens = chunk.get("tokens")
        if not isinstance(tokens, list) or not tokens:
            raise RuntimeError("vipocket_chunk_tokens_missing")
        ids = np.asarray([tokens], dtype=np.int64)
        audio = session.run(
            ["output"],
            {
                "input": ids,
                "input_lengths": np.asarray([len(tokens)], dtype=np.int64),
                "scales": np.asarray([0.667, 1.0, 0.45], dtype=np.float32),
            },
        )[0].reshape(-1)
        if not audio.size or not np.isfinite(audio).all():
            raise RuntimeError("vipocket_invalid_audio_output")
        audio_parts.append(audio.astype(np.float32, copy=False))
        audio_parts.append(np.zeros(2400, dtype=np.float32))

    waveform = np.concatenate(audio_parts) if audio_parts else np.zeros(0, dtype=np.float32)
    if not waveform.size:
        raise RuntimeError("vipocket_empty_audio")
    sf.write(str(output_path), waveform, 24000, subtype="PCM_16")
    return {
        "status": "audio_generated_local",
        "audio_path": str(output_path),
        "sample_rate": 24000,
        "duration_seconds": round(len(waveform) / 24000, 2),
        "chunks": len(chunks),
        "publishable": False,
        "publication_status": "not_scheduled",
        "note": "Giọng đọc tổng hợp cần nghe kiểm tra trước khi dùng; chưa xác nhận chất lượng hoặc quyền của tư liệu hình ảnh.",
    }
