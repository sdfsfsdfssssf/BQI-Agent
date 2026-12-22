import os
import tempfile
import unittest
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

    def test_fails_closed_when_cpp_runtime_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            os.environ,
            {"BQI_DONGLAO_ENABLED": "1", "BQI_DONGLAO_CPP_TOOLS": str(Path(tmp) / "missing")},
        ):
            with self.assertRaisesRegex(RuntimeError, "donglao_cpp_tools_not_installed"):
                provider.synthesize_donglao("Xin chào", "a" * 12)


if __name__ == "__main__":
    unittest.main()
