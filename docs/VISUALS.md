# Original visual cards

The visual-card generator creates original text-led PNG scene cards from the draft script.
It does not download, copy, or transform third-party videos, photos, or music.

## Install

```bash
python -m pip install -r requirements.txt
```

## Generate cards

```bash
python -m bqi_agent.visuals_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
python -m bqi_agent.visuals_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format long
```

Cards are written under `output/production/idea-XX-{long|short}/visuals/`.
Set `BQI_FONT_PATH` to a font file that supports Vietnamese if the system default font does not.

These are visual prototypes, not finished videos. Final rendering remains gated on editorial approval,
voice-over, rights verification for every external asset, and audio/video quality checks.
