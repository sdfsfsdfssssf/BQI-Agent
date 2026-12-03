import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import sys

from bqi_agent.voice import script_text, synthesize_text, synthesize_natural_text


class VoiceTests(unittest.TestCase):
    def test_extracts_long_and_short_dialogue(self):
        text = script_text({"beats":[{"dialogue":" Xin chào "},{"dialogue":"Cái kết bất ngờ"}]})
        self.assertEqual(text, "Xin chào\nCái kết bất ngờ")

    def test_requires_existing_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                synthesize_text("Xin chào", Path(tmp) / "missing.onnx", Path(tmp) / "voice.wav")

    def test_vieneu_natural_voice_adapter_saves_audio(self):
        class FakeEngine:
            def infer(self, text, voice):
                self.text = text
                self.voice = voice
                return b"audio"
            def save(self, audio, path):
                Path(path).write_bytes(b"RIFF-natural")
        fake_module = SimpleNamespace(Vieneu=FakeEngine)
        with patch.dict(sys.modules, {"vieneu": fake_module}):
            with tempfile.TemporaryDirectory() as tmp:
                output = synthesize_natural_text("Xin chào các bạn", Path(tmp) / "natural.wav", "Thái Sơn")
                self.assertTrue(output.is_file())
                self.assertGreater(output.stat().st_size, 0)

    @patch("bqi_agent.voice.subprocess.run")
    def test_writes_and_verifies_wav(self, run):
        def fake_run(args, **kwargs):
            output = Path(args[args.index("--output_file") + 1])
            output.write_bytes(b"RIFF-test")
            return SimpleNamespace(returncode=0, stderr="", stdout="")
        run.side_effect = fake_run
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp) / "vi.onnx"
            model.write_bytes(b"model")
            output = synthesize_text("Xin chào", model, Path(tmp) / "voice.wav")
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 0)
            self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
