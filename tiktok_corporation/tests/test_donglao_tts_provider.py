import sys
import tempfile
import types
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import donglao_tts_provider as provider


class FakeResult:
    audio = [0.0] * 2400
    sample_rate = 24000
    duration = 0.1

    def save(self, path):
        with wave.open(path, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(24000)
            wav.writeframes(b"\x00\x00" * 2400)


class FakeEngine:
    def synthesize(self, text, voice, seed=0):
        self.last = (text, voice, seed)
        return FakeResult()


class DongLaoProviderTests(unittest.TestCase):
    def setUp(self):
        provider._ENGINE = None

    def tearDown(self):
        provider._ENGINE = None

    def test_rejects_empty_text_before_loading_runtime(self):
        with self.assertRaisesRegex(ValueError, "tts_text_required_or_too_long"):
            provider.synthesize_donglao("", "a" * 12)

    def test_rejects_invalid_job_id(self):
        with self.assertRaisesRegex(ValueError, "invalid_tts_job_id"):
            provider.synthesize_donglao("Xin chào", "../escape")

    def test_fails_closed_when_disabled(self):
        with patch.dict("os.environ", {"BQI_DONGLAO_ENABLED": "0"}):
            with self.assertRaisesRegex(RuntimeError, "donglao_tts_disabled"):
                provider.synthesize_donglao("Xin chào", "a" * 12)

    def test_generates_valid_mono_24khz_wav_with_mock_runtime(self):
        fake = FakeEngine()
        module = types.SimpleNamespace(RustTTS=types.SimpleNamespace(from_pretrained=lambda **kwargs: fake))
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            "os.environ", {"BQI_DONGLAO_ENABLED": "1", "BQI_DONGLAO_PRECISION": "q8_0"}
        ), patch.dict(sys.modules, {"donglaotts_rs": module}):
            result = provider.synthesize_donglao("Xin chào BQI", "b" * 12, "bich-tinh", tmp)
            self.assertEqual(result["status"], "audio_generated_local")
            self.assertEqual(result["sample_rate"], 24000)
            self.assertTrue(Path(result["audio_path"]).is_file())
            self.assertEqual(fake.last, ("Xin chào BQI", "bich-tinh", 0))

    def test_rejects_invalid_voice_id(self):
        with self.assertRaisesRegex(ValueError, "invalid_donglao_voice_id"):
            provider.synthesize_donglao("Xin chào", "c" * 12, "../voice")


if __name__ == "__main__":
    unittest.main()
