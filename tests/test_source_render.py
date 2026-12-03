import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from bqi_agent.render_source import render_source_video


class SourceRenderTests(unittest.TestCase):
    def test_preserves_source_frame_and_aligns_subtitles_to_voice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.mp4"
            voice = root / "voice.wav"
            subtitles = root / "captions.srt"
            output = root / "rendered.mp4"
            source.write_bytes(b"source")
            voice.write_bytes(b"voice")
            subtitles.write_text(
                "1\n00:00:00,000 --> 00:00:02,000\nXin chào\n\n"
                "2\n00:00:02,000 --> 00:00:04,000\nViệt Nam\n",
                encoding="utf-8",
            )
            def fake_run(command, **kwargs):
                Path(command[-1]).write_bytes(b"rendered")
                return SimpleNamespace(returncode=0, stderr="", stdout="")
            with patch("bqi_agent.render_source._probe_duration", return_value=8.0), patch(
                "bqi_agent.render_source.subprocess.run", side_effect=fake_run
            ) as run:
                result = render_source_video(source, voice, subtitles, output, "short")
            command = run.call_args.args[0]
            self.assertIn("pad=1080:1920", " ".join(command))
            self.assertNotIn("crop=1080:1920", " ".join(command))
            self.assertEqual(result.read_bytes(), b"rendered")
            synced = output.with_suffix(".synced.srt").read_text(encoding="utf-8")
            self.assertIn("00:00:08,000", synced)


if __name__ == "__main__":
    unittest.main()
