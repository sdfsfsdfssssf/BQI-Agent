# Vietnamese voice generation

The agent supports local speech synthesis through Piper TTS.

## Current workflow model

The GitHub Actions workflow uses the Vietnamese `vi_VN-vais1000-medium` voice from
[rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices/tree/main/vi/vi_VN/vais1000/medium).
The model repository is marked MIT. Its model card identifies the Vais-1000 Vietnamese
Speech Synthesis Corpus as CC BY 4.0. The agent records this license information and
adds attribution to the YouTube description when this known model is used.

Attribution source:
- Model: rhasspy/piper-voices, `vi_VN/vais1000/medium` (MIT).
- Dataset: Vais-1000 Vietnamese Speech Synthesis Corpus (CC BY 4.0):
  https://ieee-dataport.org/documents/vais-1000-vietnamese-speech-synthesis-corpus

If a different model file is supplied, the agent does not assume its license. It marks
the voice asset as unverified and blocks the rights preflight until its license is
reviewed and recorded.

## Requirements

1. Install Piper TTS in the execution environment: `python -m pip install piper-tts`.
2. Keep model files outside Git; do not commit large model files or private credentials.
3. Set `PIPER_MODEL_PATH` to the local `.onnx` model path.

## Generate one voice track

```bash
python -m bqi_agent.voice_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format long
python -m bqi_agent.voice_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
```

The command writes a WAV under `output/production/` and updates the matching manifest
only after a non-empty file exists. Generated speech still needs listening review for
pronunciation, pacing and suitability before publication.
