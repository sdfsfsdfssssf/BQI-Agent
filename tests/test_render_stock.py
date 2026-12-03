import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from bqi_agent.render_stock import render_stock_preview


class StockRenderTests(unittest.TestCase):
    def test_consumes_manifest_written_by_stock_media_adapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            production = root / "production"
            folder = production / "idea-01-short"
            folder.mkdir(parents=True)
            clip = folder / "footage-01.mp4"
            clip.write_bytes(b"fake-video")
            voice = production / "idea-01-short-voice.wav"
            with wave.open(str(voice), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(8000)
                wav.writeframes(b"\x00\x00" * 8000)
            (production / "idea-01-short.srt").write_text(
                "1\n00:00:00,000 --> 00:00:01,000\nXin chào\n", encoding="utf-8"
            )
            (production / "idea-01-short-manifest.json").write_text(
                json.dumps({"publishing_status": "disabled"}), encoding="utf-8"
            )
            (folder / "stock-footage-manifest.json").write_text(json.dumps({
                "asset_origin": "licensed_stock_video_api",
                "downloaded_count": 1,
                "assets": [{
                    "provider": "Pixabay",
                    "license": "Pixabay Content License",
                    "local_path": str(clip),
                }],
            }), encoding="utf-8")
            plan = root / "plan.json"
            plan.write_text(json.dumps({"ideas": [{
                "rank": 1,
                "scripts": {"short_video": {"beats": [{"time": "00:00-00:01"}]}},
            }]}), encoding="utf-8")

            def fake_ffmpeg(args, timeout=1200):
                Path(args[-1]).write_bytes(b"mp4-preview")

            with patch("bqi_agent.render_stock._run", side_effect=fake_ffmpeg):
                result = render_stock_preview(plan, 1, "short", voice)

            self.assertTrue(result.is_file())
            self.assertEqual(result.read_bytes(), b"mp4-preview")
            report = json.loads((folder / "stock-render-report.json").read_text(encoding="utf-8"))
            self.assertFalse(report["publishable"])
            self.assertEqual(report["copyright_confirmation"], "disabled_by_owner_configuration")


if __name__ == "__main__":
    unittest.main()
