import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import donglao_tts_provider as provider


class DongLaoAdapterTests(unittest.TestCase):
    def test_rejects_empty_text(self):
        with self.assertRaisesRegex(ValueError, "tts_text_required_or_too_long"):
            provider.synthesize_donglao("", "0123456789ab")

    def test_rejects_invalid_job_id(self):
        with self.assertRaisesRegex(ValueError, "invalid_tts_job_id"):
            provider.synthesize_donglao("Xin chào", "../unsafe")

    def test_rejects_invalid_voice_id(self):
        with self.assertRaisesRegex(ValueError, "invalid_donglao_voice_id"):
            provider.synthesize_donglao("Xin chào", "0123456789ab", voice_id="../voice")

    def test_fails_closed_when_disabled(self):
        with patch.dict(os.environ, {"BQI_DONGLAO_ENABLED": ""}):
            provider._ENGINE = None
            provider._VOICE = None
            with self.assertRaisesRegex(RuntimeError, "donglao_tts_disabled"):
                provider.synthesize_donglao("Xin chào", "0123456789ab")
        provider._ENGINE = None
        provider._VOICE = None


if __name__ == "__main__":
    unittest.main()
