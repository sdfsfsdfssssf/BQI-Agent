from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from .production import rights_preflight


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
    audio = engine.infer(text.strip(), voice=voice)
    engine.save(audio, str(output))
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("VieNeu-TTS kết thúc nhưng không tạo được WAV.")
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
        result = synthesize_natural_text(text, output_path, voice=voice_name)
        provider_label = f"VieNeu-TTS v3 Turbo ({voice_name})"
    elif provider == "piper":
        selected_model = model_path or os.environ.get("PIPER_MODEL_PATH")
        if not selected_model:
            raise RuntimeError("Hãy đặt PIPER_MODEL_PATH để dùng Piper fallback.")
        result = synthesize_text(text, selected_model, output_path)
        provider_label = "Piper TTS fallback"
    else:
        raise ValueError("BQI_TTS_PROVIDER chỉ nhận 'vieneu' hoặc 'piper'.")
    manifest_path = output_dir / f"idea-{rank:02d}-{video_format}-manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["voice_status"] = "generated"
        manifest["voice_provider"] = provider_label
        manifest["voice_file"] = result.name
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
                "permission_verified": True,
                "attribution": attribution,
            })
            if attribution not in attributions:
                attributions.append(attribution)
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
                "permission_verified": False,
            })
        manifest["asset_register"] = assets
        manifest["attributions"] = attributions
        manifest["rights_preflight"] = rights_preflight(assets)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
