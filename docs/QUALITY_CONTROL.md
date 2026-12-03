# Technical quality control

Run ffprobe-based checks against the generated MP4:

```bash
python -m bqi_agent.media_qc_cli --video output/production/idea-01-short/preview-short.mp4 --format short
python -m bqi_agent.media_qc_cli --video output/production/idea-01-long/preview-long.mp4 --format long
```

The report checks stream presence, aspect/orientation, minimum resolution, positive duration,
H.264 video, and audio presence. A silent prototype intentionally fails the audio check.
Passing technical QC does not approve script accuracy, copyright, music, voice pronunciation,
privacy, or YouTube policy compliance.
