import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import sys

from bqi_agent.voice import script_text, synthesize_text, synthesize_natural_text, synthesize_natural_script, synthesize_plan_item, _speaker_voice_map, write_voice_synced_srt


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
    def test_invalid_speaker_map_blocks_instead_of_using_espeak_fallback(self, run):
        import json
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
                with self.assertRaisesRegex(RuntimeError, "production is blocked"):
                    synthesize_plan_item(plan_path, 1, "long")
            run.assert_not_called()
            self.assertFalse((root / "production" / "idea-01-long-voice.wav").exists())
            data = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertNotIn("voice_provider", data)

    @patch("bqi_agent.voice.synthesize_text")
    def test_piper_provider_writes_voice_report_to_manifest(self, synthesize):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "plan.json"
            plan_path.write_text(json.dumps({
                "ideas": [{
                    "rank": 1,
                    "scripts": {
                        "long_video": {
                            "sections": [
                                {"speaker": "Người dẫn", "narration": "Xin chào."},
                                {"speaker": "Nhân vật A", "narration": "Tôi đây."},
                            ]
                        }
                    }
                }]
            }), encoding="utf-8")
            manifest = root / "production" / "idea-01-long-manifest.json"
            manifest.parent.mkdir(parents=True, exist_ok=True)
            manifest.write_text("{}", encoding="utf-8")
            wav = root / "production" / "idea-01-long-voice.wav"
            wav.write_bytes(b"RIFF-test")
            synthesize.return_value = wav
            model = root / "vi.onnx"
            model.write_bytes(b"model")
            with patch.dict("os.environ", {
                "BQI_TTS_PROVIDER": "piper",
                "PIPER_MODEL_PATH": str(model),
            }, clear=False):
                result = synthesize_plan_item(plan_path, 1, "long")
            self.assertEqual(result, wav)
            data = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(data["voice_status"], "generated")
            self.assertEqual(data["voice_provider"], "Piper TTS fallback")
            self.assertEqual(data["voice_render"]["mode"], "single_voice_piper")
            self.assertEqual(data["voice_render"]["segments_rendered"], 2)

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

    def test_voice_report_records_actual_segment_offsets_and_writes_synced_srt(self):
        import numpy as np
        import soundfile as sf
        class FakeEngine:
            sample_rate = 1000
            def list_preset_voices(self):
                return [("Thái Sơn", "Thái Sơn")]
            def infer(self, text, voice):
                return np.ones(500 if text == "Câu một." else 1000, dtype=np.float32) * 0.1
        fake_module = SimpleNamespace(Vieneu=FakeEngine)
        with patch.dict(sys.modules, {"vieneu": fake_module}):
            with tempfile.TemporaryDirectory() as tmp:
                output, report = synthesize_natural_script(
                    {"sections": [
                        {"speaker": "A", "narration": "Câu một."},
                        {"speaker": "B", "narration": "Câu hai."},
                    ]},
                    Path(tmp) / "voice.wav",
                    default_voice="Thái Sơn",
                    pause_ms=200,
                )
                self.assertEqual(report["segment_timing"][0]["start"], 0.0)
                self.assertEqual(report["segment_timing"][0]["end"], 0.5)
                self.assertEqual(report["segment_timing"][1]["start"], 0.7)
                self.assertEqual(report["segment_timing"][1]["end"], 1.7)
                srt = write_voice_synced_srt(report, Path(tmp) / "voice.srt")
                content = srt.read_text(encoding="utf-8")
                self.assertIn("00:00:00,000 --> 00:00:00,500", content)
                self.assertIn("00:00:00,700 --> 00:00:01,700", content)
                self.assertIn("Câu một.", content)
                self.assertIn("Câu hai.", content)
                audio, rate = sf.read(output)
                self.assertEqual(rate, 1000)
                self.assertEqual(len(audio), 1700)

    def test_places_dubbed_segments_at_source_timestamps(self):
        import numpy as np
        class FakeEngine:
            sample_rate = 1000
            def list_preset_voices(self):
                return [("Thái Sơn", "Thái Sơn")]
            def infer(self, text, voice):
                return np.ones(500, dtype=np.float32) * 0.1
        fake_module = SimpleNamespace(Vieneu=FakeEngine)
        with patch.dict(sys.modules, {"vieneu": fake_module}):
            with tempfile.TemporaryDirectory() as tmp:
                output, report = synthesize_natural_script(
                    {"sections": [
                        {"speaker": "A", "narration": "Lời một.", "start_seconds": 1.0, "end_seconds": 2.0},
                        {"speaker": "B", "narration": "Lời hai.", "start_seconds": 2.0, "end_seconds": 3.0},
                    ]},
                    Path(tmp) / "timed.wav", default_voice="Thái Sơn", pause_ms=0,
                )
                self.assertEqual(report["timing_mode"], "source_transcript_timestamps")
                self.assertEqual(report["segment_timing"][0]["start"], 1.0)
                self.assertEqual(report["segment_timing"][1]["start"], 2.0)
                self.assertEqual(report["duration_seconds"], 2.5)

    def test_blocks_when_translated_dialogue_overlaps_next_source_cue(self):
        import numpy as np
        class FakeEngine:
            sample_rate = 1000
            def list_preset_voices(self):
                return [("Thái Sơn", "Thái Sơn")]
            def infer(self, text, voice):
                return np.ones(1500, dtype=np.float32) * 0.1
        fake_module = SimpleNamespace(Vieneu=FakeEngine)
        with patch.dict(sys.modules, {"vieneu": fake_module}):
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaisesRegex(ValueError, "chồng lên cue kế tiếp"):
                    synthesize_natural_script(
                        {"sections": [
                            {"speaker": "A", "narration": "Lời một.", "start_seconds": 0.0, "end_seconds": 1.0},
                            {"speaker": "B", "narration": "Lời hai.", "start_seconds": 1.0, "end_seconds": 2.0},
                        ]},
                        Path(tmp) / "overlap.wav", default_voice="Thái Sơn", pause_ms=0,
                    )

    @patch("bqi_agent.voice.synthesize_natural_script")
    def test_plan_item_replaces_estimated_subtitles_with_measured_voice_timing(self, synthesize):
        import json
        import numpy as np
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = root / "plan.json"
            plan.write_text(json.dumps({
                "ideas": [{
                    "rank": 1,
                    "scripts": {
                        "long_video": {
                            "sections": [
                                {"speaker": "SPEAKER_00", "narration": "Xin chào."},
                                {"speaker": "SPEAKER_01", "narration": "Tạm biệt."},
                            ]
                        }
                    }
                }]
            }), encoding="utf-8")
            production = root / "production"
            production.mkdir()
            wav = production / "idea-01-long-voice.wav"
            wav.write_bytes(b"RIFF-test")
            subtitle = production / "idea-01-long.srt"
            subtitle.write_text("estimated subtitles", encoding="utf-8")
            manifest = production / "idea-01-long-manifest.json"
            manifest.write_text("{}", encoding="utf-8")
            synthesize.return_value = (wav, {
                "mode": "speaker_mapped",
                "segments_rendered": 2,
                "segment_timing": [
                    {"start": 0.0, "end": 0.8, "text": "Xin chào.", "speaker": "SPEAKER_00"},
                    {"start": 1.0, "end": 1.7, "text": "Tạm biệt.", "speaker": "SPEAKER_01"},
                ],
            })
            with patch.dict("os.environ", {"BQI_TTS_PROVIDER": "vieneu"}, clear=False):
                result = synthesize_plan_item(plan, 1, "long")
            self.assertEqual(result, wav)
            synced = subtitle.read_text(encoding="utf-8")
            self.assertNotEqual(synced, "estimated subtitles")
            self.assertIn("00:00:00,000 --> 00:00:00,800", synced)
            self.assertIn("00:00:01,000 --> 00:00:01,700", synced)
            saved_manifest = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(saved_manifest["voice_render"]["segment_timing"][1]["start"], 1.0)


if __name__ == "__main__":
    unittest.main()
