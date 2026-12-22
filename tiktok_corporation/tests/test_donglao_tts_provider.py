import os
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import donglao_tts_provider as provider


class DongLaoProviderTests(unittest.TestCase):
    def setUp(self):
        provider._ENGINE = None
        provider._VOICE = None

    def tearDown(self):
        provider._ENGINE = None
        provider._VOICE = None

    def test_rejects_empty_text_before_loading_runtime(self):
        with self.assertRaisesRegex(ValueError, "tts_text_required_or_too_long"):
            provider.synthesize_donglao("", "a" * 12)

    def test_rejects_invalid_job_id(self):
        with self.assertRaisesRegex(ValueError, "invalid_tts_job_id"):
            provider.synthesize_donglao("Xin chào", "../escape")

    def test_rejects_invalid_voice_id(self):
        with self.assertRaisesRegex(ValueError, "invalid_donglao_voice_id"):
            provider.synthesize_donglao("Xin chào", "a" * 12, "../voice")

    def test_fails_closed_when_disabled(self):
        with patch.dict(os.environ, {"BQI_DONGLAO_ENABLED": "0"}):
            with self.assertRaisesRegex(RuntimeError, "donglao_tts_disabled"):
                provider.synthesize_donglao("Xin chào", "a" * 12)

    def test_generates_valid_mono_24khz_wav_from_cpp_tuple(self):
        class FakeEngine:
            sample_rate = 24000

            def synthesize(self, text, voice, seed=0):
                self.last = (text, voice, seed)
                return ([0.1] * 2400, {"duration": 0.1})

        fake = FakeEngine()
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            provider, "_load_engine", return_value=(fake, "voice-object")
        ):
            result = provider.synthesize_donglao("Xin chào BQI", "b" * 12, "bich-tinh", tmp)
            self.assertEqual(result["status"], "audio_generated_local")
            self.assertEqual(result["sample_rate"], 24000)
            self.assertTrue(Path(result["audio_path"]).is_file())
            with wave.open(result["audio_path"], "rb") as wav:
                self.assertEqual(wav.getnchannels(), 1)
                self.assertEqual(wav.getframerate(), 24000)
                self.assertEqual(wav.getnframes(), 2400)
            self.assertEqual(fake.last, ("Xin chào BQI", "voice-object", 0))

    def test_fails_closed_when_cpp_runtime_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            os.environ,
            {"BQI_DONGLAO_ENABLED": "1", "BQI_DONGLAO_CPP_TOOLS": str(Path(tmp) / "missing")},
        ):
            with self.assertRaisesRegex(RuntimeError, "donglao_cpp_tools_not_installed"):
                provider.synthesize_donglao("Xin chào", "a" * 12)


if __name__ == "__main__":
    unittest.main()
