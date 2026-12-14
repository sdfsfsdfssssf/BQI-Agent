import hashlib
import json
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


if __name__ == "__main__":
    unittest.main()
