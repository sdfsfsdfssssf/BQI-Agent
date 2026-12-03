import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import sys

from bqi_agent.voice import script_text, synthesize_text, synthesize_natural_text, synthesize_natural_script, synthesize_plan_item, _speaker_voice_map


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
            def list_preset_voices(self):
                return [("Thái Sơn", "Thái Sơn")]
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

    def test_speaker_aware_vieneu_render_uses_character_voice_mapping(self):
        import numpy as np
        import soundfile as sf
        class FakeEngine:
            sample_rate = 48000
            def __init__(self):
                self.calls = []
            def list_preset_voices(self):
                return [("Mai Anh", "Mai Anh"), ("Hải Đăng", "Hải Đăng"), ("Thái Sơn", "Thái Sơn")]
            def infer(self, text, voice):
                self.calls.append((text, voice))
                return np.ones(480, dtype=np.float32) * (0.1 if voice == "Mai Anh" else 0.2)
        engine = FakeEngine()
        fake_module = SimpleNamespace(Vieneu=lambda: engine)
        script = {"sections": [
            {"speaker": "Nhân vật A", "narration": "Xin chào."},
            {"speaker": "Nhân vật B", "narration": "Tôi đây."},
        ]}
        with patch.dict(sys.modules, {"vieneu": fake_module}):
            with tempfile.TemporaryDirectory() as tmp:
                output, report = synthesize_natural_script(
                    script, Path(tmp) / "dialogue.wav", default_voice="Thái Sơn",
                    speaker_voices={"Nhân vật A": "Mai Anh", "Nhân vật B": "Hải Đăng"},
                )
                audio, sr = sf.read(output)
                self.assertEqual(sr, 48000)
                self.assertGreater(len(audio), 960)
                self.assertEqual(engine.calls, [("Xin chào.", "Mai Anh"), ("Tôi đây.", "Hải Đăng")])
                self.assertEqual(report["mode"], "speaker_mapped")
                self.assertEqual(report["speaker_voice_map"]["Nhân vật B"], "Hải Đăng")


    def test_speaker_aware_render_rejects_unknown_voice_before_inference(self):
        import numpy as np
        class FakeEngine:
            sample_rate = 48000
            def list_preset_voices(self):
                return [("Thái Sơn", "Thái Sơn")]
            def infer(self, text, voice):
                raise AssertionError("infer must not run for an invalid preset")
        fake_module = SimpleNamespace(Vieneu=FakeEngine)
        script = {"sections": [{"speaker": "Nhân vật A", "narration": "Xin chào."}]}
        with patch.dict(sys.modules, {"vieneu": fake_module}):
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaisesRegex(ValueError, "Mai Anh"):
                    synthesize_natural_script(
                        script, Path(tmp) / "dialogue.wav",
                        default_voice="Thái Sơn", speaker_voices={"Nhân vật A": "Mai Anh"},
                    )

    def test_speaker_voice_map_rejects_invalid_json(self):
        with self.assertRaises(ValueError):
            _speaker_voice_map("{invalid")

    def test_speaker_voice_map_requires_nonempty_voice_names(self):
        with self.assertRaises(ValueError):
            _speaker_voice_map('{"Nhân vật A": ""}')


    @patch("bqi_agent.voice.subprocess.run")
    def test_invalid_speaker_map_uses_espeak_fallback(self, run):
        import json
        def fake_run(args, **kwargs):
            output = Path(args[args.index("-w") + 1])
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(b"RIFF-espeak-fallback")
            return SimpleNamespace(returncode=0, stderr="", stdout="")
        run.side_effect = fake_run
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "plan.json"
            plan_path.write_text(json.dumps({
                "ideas": [{
                    "rank": 1,
                    "scripts": {
                        "long_video": {
                            "sections": [{"speaker": "Người dẫn", "narration": "Xin chào các bạn."}]
                        }
                    }
                }]
            }), encoding="utf-8")
            manifest = root / "production" / "idea-01-long-manifest.json"
            manifest.parent.mkdir(parents=True, exist_ok=True)
            manifest.write_text("{}", encoding="utf-8")
            with patch.dict("os.environ", {
                "BQI_TTS_PROVIDER": "vieneu",
                "BQI_TTS_SPEAKER_MAP_JSON": "{invalid",
            }, clear=False):
                output = synthesize_plan_item(plan_path, 1, "long")
            self.assertTrue(output.is_file())
            data = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertIn("eSpeak NG Vietnamese fallback", data["voice_provider"])
            self.assertEqual(data["voice_render"]["mode"], "single_fallback")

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
