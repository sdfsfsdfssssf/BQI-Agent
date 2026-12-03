# Technical quality control

Run FFprobe-based checks against the generated MP4:

```bash
python -m bqi_agent.media_qc_cli --video output/production/idea-01-short/preview-short.mp4 --format short
python -m bqi_agent.media_qc_cli --video output/production/idea-01-long/preview-long.mp4 --format long
```

The report checks stream presence, aspect/orientation, minimum resolution, positive duration,
H.264 video and audio presence. A silent prototype intentionally fails the audio check.

Passing technical QC does not approve script accuracy, voice pronunciation, privacy,
music rights, likeness/property/trademark rights or YouTube policy compliance. The separate
manual copyright-confirmation gate has been disabled by owner configuration; this QC report
does not make a legal determination or confirm that media is cleared for a particular use.
