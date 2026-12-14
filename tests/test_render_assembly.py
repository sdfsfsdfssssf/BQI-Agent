import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from bqi_agent.render_assembly import render_footage_assembly


class FootageAssemblyTests(unittest.TestCase):
    def _plan(self, root: Path, duration=4.0):
        source = root / "real-source.mp4"
        voice = root / "voice.wav"
        srt = root / "captions.srt"
        source.write_bytes(b"real source bytes")
        voice.write_bytes(b"voice bytes")
        srt.write_text("1\n00:00:00,000 --> 00:00:04,000\nXin chào\n", encoding="utf-8")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        plan = {
            "version": 1,
            "video_format": "long",
            "voiceover": "voice.wav",
            "subtitles": "captions.srt",
            "source_origin": "unknown",
            "reuse_rights_status": "unknown",
            "segments": [{"source": "real-source.mp4", "sha256": digest,
                          "in_seconds": 1.0, "out_seconds": duration + 1.0}],
        }
        path = root / "edit-plan.json"
        path.write_text(json.dumps(plan), encoding="utf-8")
        return path, source

    def test_renders_explicit_source_trim_and_never_loops_footage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan, _ = self._plan(root, 4.0)

            def fake_run(command, **kwargs):
                Path(command[-1]).write_bytes(b"mp4-preview")
                return SimpleNamespace(returncode=0, stderr="", stdout="")

            with patch("bqi_agent.render_assembly._probe_duration", side_effect=[10.0, 4.0]), patch(
                "bqi_agent.render_assembly.subprocess.run", side_effect=fake_run
            ) as run:
                result = render_footage_assembly(plan)
            command = run.call_args.args[0]
            joined = " ".join(command)
            self.assertIn("trim=start=1.000000:end=5.000000", joined)
            self.assertNotIn("-stream_loop", command)
            self.assertIn("concat=n=1", joined)
            self.assertTrue(result.is_file())
            report = json.loads(result.with_suffix(".render-report.json").read_text())
            self.assertFalse(report["publishable"])
            self.assertFalse(report["synthetic_scenes_used"])

    def test_rejects_source_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, _ = self._plan(Path(tmp))
            data = json.loads(plan.read_text())
            data["segments"][0]["sha256"] = "0" * 64
            plan.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                render_footage_assembly(plan)

    def test_rejects_voiceover_that_does_not_fit_selected_footage(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, _ = self._plan(Path(tmp), 4.0)
            with patch("bqi_agent.render_assembly._probe_duration", side_effect=[10.0, 9.0]), patch(
                "bqi_agent.render_assembly.subprocess.run"
            ) as run:
                with self.assertRaisesRegex(ValueError, "does not match"):
                    render_footage_assembly(plan)
            run.assert_not_called()

    def test_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, _ = self._plan(Path(tmp))
            data = json.loads(plan.read_text())
            data["segments"][0]["source"] = "../outside.mp4"
            plan.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "escapes"):
                render_footage_assembly(plan)

    def test_rejects_output_overwriting_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, source = self._plan(Path(tmp))
            with patch("bqi_agent.render_assembly._probe_duration", side_effect=[10.0, 4.0]):
                with self.assertRaisesRegex(ValueError, "must not overwrite"):
                    render_footage_assembly(plan, output_path=source)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools unavailable")
    def test_real_ffmpeg_assembly_produces_playable_video_with_voice_and_subtitles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.mp4"
            voice = root / "voice.wav"
            srt = root / "captions.srt"
            subprocess.run([
                "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                "color=c=blue:s=320x240:r=25:d=5", "-an", "-c:v", "libx264",
                "-pix_fmt", "yuv420p", str(source)
            ], check=True, timeout=60)
            subprocess.run([
                "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                "sine=frequency=440:duration=4", "-c:a", "pcm_s16le", str(voice)
            ], check=True, timeout=60)
            srt.write_text(
                "1\\n00:00:00,000 --> 00:00:04,000\\nXin chào\\n",
                encoding="utf-8",
            )
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            plan = root / "edit-plan.json"
            plan.write_text(json.dumps({
                "version": 1,
                "video_format": "short",
                "voiceover": "voice.wav",
                "subtitles": "captions.srt",
                "segments": [{
                    "source": "source.mp4", "sha256": digest,
                    "in_seconds": 0.0, "out_seconds": 4.0
                }]
            }), encoding="utf-8")
            output = render_footage_assembly(plan)
            probe = subprocess.run([
                "ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height",
                "-of", "json", str(output)
            ], capture_output=True, text=True, check=True, timeout=60)
            streams = json.loads(probe.stdout)["streams"]
            self.assertTrue(any(s.get("codec_type") == "video" and s.get("width") == 1080
                                and s.get("height") == 1920 for s in streams))
            self.assertTrue(any(s.get("codec_type") == "audio" for s in streams))
            self.assertTrue(any(s.get("codec_type") == "subtitle" for s in streams))


if __name__ == "__main__":
    unittest.main()
