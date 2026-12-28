"""Download the public Vietnamese Piper v3 ONNX voice model at build time."""
from pathlib import Path
from huggingface_hub import hf_hub_download

REPO_ID = "CakeByVPBank/piper-pgl-v4-vi_VN-version39_epoch39"
FILES = (
    "vi_VN-csa-voice-piper-v3-medium.onnx",
    "vi_VN-csa-voice-piper-v3-medium.onnx.json",
)
MODEL_DIR = Path(__file__).resolve().parent / "models"
MODEL_DIR.mkdir(parents=True, exist_ok=True)

for filename in FILES:
    downloaded = hf_hub_download(
        repo_id=REPO_ID,
        filename=filename,
        local_dir=str(MODEL_DIR),
    )
    print(f"Model asset ready: {Path(downloaded).name} ({Path(downloaded).stat().st_size} bytes)")
