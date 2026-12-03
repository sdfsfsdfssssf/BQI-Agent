# Vietnamese voice generation

The agent supports natural Vietnamese narration through VieNeu-TTS v3 Turbo, with Piper
available as a separately configured fallback.

## VieNeu-TTS (preferred)

Install production dependencies:
```bash
python -m pip install -r requirements-production.txt
```

The default preset is `Thái Sơn`. Change it with `BQI_TTS_VOICE`. The project checks
configured voice IDs against `Vieneu.list_preset_voices()` before synthesis.

For character-aware dialogue, configure GitHub Actions Secret
`BQI_TTS_SPEAKER_MAP_JSON` as a JSON object mapping speaker labels to exact VieNeu preset
voice IDs, for example:
```json
{"Nhân vật A":"Mai Anh","Nhân vật B":"Hải Đăng","Người dẫn":"Thái Sơn"}
```

Every segment with a `speaker` field is synthesized with the matching preset. Unmapped
speakers use the default voice and are recorded in the voice report; they are not counted
as fully character-mapped dubbing. Invalid preset IDs fail before audio inference begins.

## Piper fallback

Set `BQI_TTS_PROVIDER=piper` and `PIPER_MODEL_PATH` to a locally installed model.
Do not assume a model's license: check the model and dataset terms before use. Piper is
not selected automatically when VieNeu fails; configure it explicitly as a fallback.

## Generate one voice track

```bash
python -m bqi_agent.voice_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format long
python -m bqi_agent.voice_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
```

The command writes a WAV under `output/production/` and updates the matching manifest
only after a non-empty file exists. Generated speech still needs listening review for
pronunciation, pacing, speaker consistency and suitability before publication.

CI uses a fake engine for unit tests unless production source and editorial packages are
configured. A passing unit test does not prove the real TTS model was downloaded or ran
successfully in a daily production job.
