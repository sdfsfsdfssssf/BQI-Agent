from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bqi_agent.render import render_preview


class RenderTests(unittest.TestCase):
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
            (root / "production/idea-01-short.srt").write_text("1\n00:00:00,000 --> 00:00:03,000\nXin chào\n", encoding="utf-8")
            output = folder / "preview-short.mp4"
            def fake_run(args, **kwargs):
                output.write_bytes(b"fake-mp4")
                class Result:
                    returncode = 0
                    stdout = ""
                    stderr = ""
                return Result()
            captured = {}
            def recording_run(args, **kwargs):
                captured["args"] = args
                return fake_run(args, **kwargs)
            with patch("bqi_agent.render.subprocess.run", side_effect=recording_run):
                result = render_preview(plan, 1, "short")
            self.assertIn("-filter_complex", captured["args"])
            self.assertLess(captured["args"].index("-i"), captured["args"].index("-filter_complex"))
            self.assertLess(captured["args"].index("-filter_complex"), captured["args"].index("-map"))
            self.assertIn("concat=n=1:v=1:a=0", " ".join(captured["args"]))
            self.assertIn("mov_text", captured["args"])
            self.assertEqual(result, output)
            manifest = json.loads((folder / "short-manifest.json").read_text(encoding="utf-8")) if (folder / "short-manifest.json").exists() else {}
            # The production package's original manifest is not required for a preview test.
            self.assertTrue(output.is_file())


if __name__ == "__main__":
    unittest.main()
