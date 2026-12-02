from __future__ import annotations

import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace


from bqi_agent.render import render_preview, _probe_duration
from bqi_agent.render_stock import render_stock_preview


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

    def test_stock_render_updates_canonical_production_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            production = root / "production"
            folder = production / "idea-01-short"
            folder.mkdir(parents=True)
            clip = folder / "clip.mp4"
            clip.write_bytes(b"source clip")
            voice = production / "idea-01-short-voice.wav"
            voice.write_bytes(b"voice")
            (production / "idea-01-short.srt").write_text(
                "1\\n00:00:00,000 --> 00:00:03,000\\nHello\\n", encoding="utf-8"
            )
            (folder / "visuals-manifest.json").write_text(json.dumps({
                "asset_origin": "licensed_stock_video_api",
                "downloaded_count": 1,
                "assets": [{
                    "provider": "Pixabay",
                    "license": "Pixabay Content License",
                    "local_path": str(clip),
                }],
            }), encoding="utf-8")
            manifest_path = production / "idea-01-short-manifest.json"
            manifest_path.write_text(json.dumps({
                "voice_provider": "VieNeu-TTS v3 Turbo (Thái Sơn)",
                "audio_included": False,
                "publishing_status": "disabled",
            }), encoding="utf-8")
            plan = root / "plan.json"
            plan.write_text(json.dumps({"ideas": [{
                "rank": 1,
                "scripts": {"short_video": {"beats": [
                    {"time": "00:00-00:03", "name": "Hook", "dialogue": "Hello"},
                ]}},
            }]}), encoding="utf-8")

            def fake_run(args, timeout=1200):
                Path(args[-1]).write_bytes(b"rendered mp4")

            with patch("bqi_agent.render_stock._probe_duration", return_value=3.0):
                with patch("bqi_agent.render_stock._run", side_effect=fake_run):
                    result = render_stock_preview(plan, 1, "short", voice)

            self.assertTrue(result.is_file())
            updated = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertTrue(updated["audio_included"])
            self.assertEqual(updated["preview_file"], str(result))
            self.assertEqual(updated["render_status"], "stock_footage_preview_rendered_not_publishable")
            self.assertEqual(updated["timing_sync_mode"], "voice_duration_scaled")
            self.assertEqual(updated["publishing_status"], "disabled")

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
