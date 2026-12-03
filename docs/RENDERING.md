# FFmpeg preview rendering

The renderer assembles the agent's original PNG scene cards into an MP4 preview.
It can optionally add a locally generated Piper WAV voice track. The SRT remains a
separate subtitle sidecar; no copyrighted footage or music is fetched.

## Install FFmpeg

- Ubuntu: `sudo apt-get update && sudo apt-get install -y ffmpeg`
- macOS: `brew install ffmpeg`
- Windows: install an official FFmpeg build and add its `bin` folder to PATH.

## Render

First generate a plan and scene cards:
```bash
python -m bqi_agent.cli run
python -m bqi_agent.render_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format short
python -m bqi_agent.render_cli --plan output/plan-YYYY-MM-DD.json --rank 1 --format long
```

If a WAV exists, it is picked up automatically from the production folder, or pass
`--voice path/to/voice.wav`.

Outputs are named `preview-short.mp4` and `preview-long.mp4`. They are previews,
not approved finished episodes. Publishing stays disabled.
