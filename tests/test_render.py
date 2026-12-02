from __future__ import annotations

import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace


from bqi_agent.render import render_preview, _probe_duration


class RenderTests(unittest.TestCase):
    def _fixture(self, root: Path):
        plan = root / "plan.json"
        plan.write_text(json.dumps({"ideas": [{
            "rank": 1, "scripts": {"short_video": {"beats": [
                {"time": "00:00-00:03", "name": "Hook", "dialogue": "Xin chào"}
            ]}}
        }]}), encoding="utf-8")
        folder = root / "production/idea-01-short"
        visuals = folder / "visuals"
        visuals.mkdir(parents=True)
        image = visuals / "scene-01.png"
        image.write_bytes(b"png")
        (folder / "visuals-manifest.json").write_text(json.dumps({
            "third_party_media_used": False, "files": [str(image)]
        }), encoding="utf-8")
        (root / "production/idea-01-short-manifest.json").write_text(
            json.dumps({"render_status": "pending"}), encoding="utf-8"
        )
        srt = root / "production/idea-01-short.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:03,000\nXin chào\n", encoding="utf-8")
        return plan, folder, srt

    def test_preview_requires_original_visual_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / "plan.json"
            plan.write_text(json.dumps({"ideas": [{
                "rank": 1, "scripts": {"short_video": {"beats": [
                    {"time": "00:00-00:03", "name": "Hook", "dialogue": "Xin chào"}
                ]}}
            }]}), encoding="utf-8")
            with self.assertRaises(FileNotFoundError):
                render_preview(plan, 1, "short")

    def test_preview_calls_ffmpeg_and_updates_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan, folder, srt = self._fixture(root)
            output = folder / "preview-short.mp4"
            captured = {}
            def fake_run(args, **kwargs):
                captured["args"] = args
                output.write_bytes(b"fake-mp4")
                class Result:
                    returncode = 0
                    stdout = ""
                    stderr = ""
                return Result()
            with patch("bqi_agent.render.subprocess.run", side_effect=fake_run):
                result = render_preview(plan, 1, "short")
            self.assertIn("-filter_complex", captured["args"])
            self.assertLess(captured["args"].index("-i"), captured["args"].index("-filter_complex"))
            self.assertLess(captured["args"].index("-filter_complex"), captured["args"].index("-map"))
            self.assertIn("concat=n=1:v=1:a=0", " ".join(captured["args"]))
            self.assertIn("zoompan=", " ".join(captured["args"]))
            production_manifest = json.loads(
                (folder.parent / "idea-01-short-manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(production_manifest["visual_motion"], "subtle_ken_burns_zoom_per_scene")
            self.assertIn("mov_text", captured["args"])
            self.assertNotIn("-shortest", captured["args"])
            self.assertEqual(result, output)
            self.assertTrue(output.is_file())

    def test_probe_duration_uses_libsndfile_for_nonstandard_wav(self):
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "vieneu-float.wav"
            audio.write_bytes(b"not parsed by wave")
            with patch("bqi_agent.render.wave.open", side_effect=wave.Error("unsupported WAV variant")):
                with patch("soundfile.info", return_value=SimpleNamespace(duration=4.25)):
                    self.assertEqual(_probe_duration(audio), 4.25)

    def test_probe_duration_falls_back_to_ffmpeg_when_libsndfile_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "vieneu-unsupported.wav"
            audio.write_bytes(b"unreadable by wave and libsndfile")
            result = SimpleNamespace(
                returncode=1,
                stdout="",
                stderr="Input #0, wav, from 'voice.wav':\\n  Duration: 00:00:04.250, bitrate: 256 kb/s\\n",
            )
            with patch("bqi_agent.render.wave.open", side_effect=wave.Error("unsupported WAV")):
                with patch("soundfile.info", side_effect=RuntimeError("libsndfile decode failed")):
                    with patch("bqi_agent.render.subprocess.run", return_value=result) as run:
                        self.assertEqual(_probe_duration(audio), 4.25)
            self.assertEqual(run.call_args.args[0][0], "ffmpeg")
            self.assertIn("-hide_banner", run.call_args.args[0])

    def test_voice_duration_scales_scenes_and_subtitles_together(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan, folder, srt = self._fixture(root)
            audio = root / "production/idea-01-short-voice.wav"
            with wave.open(str(audio), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(8000)
                wav_file.writeframes(b"\x00\x00" * 16000)
            output = folder / "preview-short.mp4"
            calls = []
            def fake_run(args, **kwargs):
                calls.append(args)
                class Result:
                    returncode = 0
                    stdout = "2.0\n" if args[0] == "ffprobe" else ""
                    stderr = ""
                if args[0] != "ffprobe":
                    output.write_bytes(b"fake-mp4")
                return Result()
            with patch("bqi_agent.render.subprocess.run", side_effect=fake_run):
                render_preview(plan, 1, "short", voice_path=audio)
            self.assertEqual(len(calls), 1)
            ffmpeg_args = calls[0]
            self.assertIn("2.000000", ffmpeg_args)
            synced_srt = output.with_suffix(".srt")
            self.assertIn("00:00:02,000", synced_srt.read_text(encoding="utf-8"))
            self.assertNotIn("00:00:03,000", synced_srt.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
