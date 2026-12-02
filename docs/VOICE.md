# Vietnamese voice generation

The agent supports optional local speech synthesis through Piper TTS.

## Requirements
1. Install Piper TTS in the execution environment: `python -m pip install piper-tts`.
2. Obtain a Vietnamese Piper voice model from a reputable source and review that model's license/usage terms before use. Keep the model files outside Git; do not commit large model files or private credentials.
3. Set `PIPER_MODEL_PATH` to the local `.onnx` model path. The matching model configuration file should be kept beside it if the model package requires one.

## Generate one voice track
After the daily plan has been created:

```bash
python -m bqi_agent.voice_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format long
python -m bqi_agent.voice_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
```

You may pass `--model /path/to/voice.onnx` instead of setting the environment variable.

The command writes a WAV under `output/production/` and updates the matching manifest only after a non-empty file exists. It does not create visuals, render a video, or publish anything. Speech is generated from the current draft, so edit and proofread the script before using it in a final video.
