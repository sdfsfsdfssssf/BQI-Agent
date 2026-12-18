import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from bqi_agent.render_source import render_source_video


class SourceRenderTests(unittest.TestCase):
    def _inputs(self, root):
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
        return source, voice, subtitles, output

    def test_preserves_source_frame_and_aligns_subtitles_without_looping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, voice, subtitles, output = self._inputs(root)

            def fake_run(command, **kwargs):
                Path(command[-1]).write_bytes(b"rendered")
                return SimpleNamespace(returncode=0, stderr="", stdout="")

            with patch("bqi_agent.render_source._probe_duration", side_effect=[8.0, 10.0]), patch(
                "bqi_agent.render_source.subprocess.run", side_effect=fake_run
            ) as run:
                result = render_source_video(source, voice, subtitles, output, "short")
            command = run.call_args.args[0]
            self.assertIn("crop=1080:1920", " ".join(command))
            self.assertIn("force_original_aspect_ratio=increase", " ".join(command))
            self.assertNotIn("pad=1080:1920", " ".join(command))
            self.assertNotIn("-stream_loop", command)
            self.assertEqual(result.read_bytes(), b"rendered")
            synced = output.with_suffix(".synced.srt").read_text(encoding="utf-8")
            self.assertIn("00:00:08,000", synced)

    def test_blocks_when_source_is_shorter_than_narration(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, voice, subtitles, output = self._inputs(Path(tmp))
            with patch("bqi_agent.render_source._probe_duration", side_effect=[8.0, 4.0]), patch(
                "bqi_agent.render_source.subprocess.run"
            ) as run:
                with self.assertRaisesRegex(ValueError, "không lặp footage"):
                    render_source_video(source, voice, subtitles, output, "long")
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
