from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest

import numpy as np
from pathlib import Path
from unittest.mock import patch

from bqi_agent.media_qc import inspect_video
from bqi_agent.render_source import render_source_video


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg/FFprobe required")
class SourceRenderFFmpegIntegrationTests(unittest.TestCase):
    def _run(self, command: list[str]) -> None:
        result = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
        if result.returncode:
            self.fail((result.stderr or result.stdout)[-3000:])

    def test_real_ffmpeg_renders_long_and_short_with_voice_and_subtitles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "douyin-source.mp4"
            voice = root / "vietnamese-voice.wav"
            subtitles = root / "vietnamese.srt"
            subtitles.write_text(
                "1\n00:00:00,000 --> 00:00:02,000\nXin chào\n\n"
                "2\n00:00:02,000 --> 00:00:04,000\nViệt Nam\n",
                encoding="utf-8",
            )
            # Synthetic fixture media tests the real FFmpeg graph; it is not a production source.
            self._run([
                "ffmpeg", "-y", "-f", "lavfi", "-i",
                "testsrc2=size=640x360:rate=25:duration=6",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=6",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest", str(source),
            ])
            self._run([
                "ffmpeg", "-y", "-f", "lavfi", "-i",
                "sine=frequency=880:sample_rate=44100:duration=4",
                "-c:a", "pcm_s16le", str(voice),
            ])

            with patch.dict("os.environ", {"BQI_SOURCE_SUBTITLE_REGION": "0.05,0.82,0.90,0.14"}):
                for video_format, expected_size in (
                    ("long", (1920, 1080)),
                    ("short", (1080, 1920)),
                ):
                    output = root / f"preview-{video_format}.mp4"
                    rendered = render_source_video(source, voice, subtitles, output, video_format)
                    self.assertTrue(rendered.is_file())
                    self.assertGreater(rendered.stat().st_size, 1024)
                    report = inspect_video(rendered, video_format)
                    self.assertTrue(report["passed_preview_technical_qc"], json.dumps(report, ensure_ascii=False))
                    self.assertEqual((report["width"], report["height"]), expected_size)
                    self.assertAlmostEqual(report["duration_seconds"], 4.0, delta=1.0)
                    self.assertAlmostEqual(report["audio_duration_seconds"], report["duration_seconds"], delta=1.5)
                    self.assertGreater(report["subtitle_duration_seconds"], 0)

                    probe = subprocess.run(
                        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(rendered)],
                        capture_output=True, text=True, timeout=30, check=True,
                    )
                    streams = json.loads(probe.stdout)["streams"]
                    self.assertEqual(sum(s.get("codec_type") == "audio" for s in streams), 1)
                    self.assertTrue(any(s.get("codec_type") == "subtitle" for s in streams))
                    decoded = subprocess.run(
                        ["ffmpeg", "-v", "error", "-i", str(rendered), "-vn", "-ac", "1",
                         "-ar", "44100", "-f", "f32le", "pipe:1"],
                        capture_output=True, timeout=30, check=True,
                    ).stdout
                    samples = np.frombuffer(decoded, dtype=np.float32)
                    self.assertGreater(len(samples), 44100)
                    window = samples[44100:88200]
                    spectrum = np.abs(np.fft.rfft(window))
                    frequencies = np.fft.rfftfreq(len(window), d=1 / 44100)
                    dominant_frequency = frequencies[int(np.argmax(spectrum))]
                    self.assertAlmostEqual(dominant_frequency, 880.0, delta=15.0)


if __name__ == "__main__":
    unittest.main()
