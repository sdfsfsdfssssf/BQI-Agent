import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


class PiperRemoteStartupSelfTest(unittest.TestCase):
    def test_oauth_callback_log_path_drops_query_parameters(self):
        self.assertEqual(server.safe_request_log_path("/oauth/tiktok/callback?code=secret&state=secret"), "/oauth/tiktok/callback")

    def test_disabled_selftest_does_not_call_remote_service(self):
        with patch.dict(os.environ, {"BQI_PIPER_REMOTE_SELFTEST_ON_START": "false"}, clear=False):
            with patch("server.synthesize_piper") as synthesize:
                server.run_optional_piper_remote_selftest()
                synthesize.assert_not_called()

    def test_enabled_selftest_validates_and_removes_temporary_wav(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav_path = Path(tmp) / "test.wav"
            wav_path.write_bytes(b"valid-test-audio")
            with patch.dict(os.environ, {"BQI_PIPER_REMOTE_SELFTEST_ON_START": "true"}, clear=False):
                with patch("server.synthesize_piper", return_value={
                    "audio_path": str(wav_path),
                    "voice_name": "Yến Nhi · Nam · Nữ",
                    "duration_seconds": 3.9,
                }) as synthesize:
                    output = io.StringIO()
                    with contextlib.redirect_stdout(output):
                        server.run_optional_piper_remote_selftest()
                    synthesize.assert_called_once()
                    self.assertIn("PIPER_REMOTE_SELFTEST_PASS", output.getvalue())
                    self.assertFalse(wav_path.exists())

    def test_failed_remote_selftest_is_reported_without_raising(self):
        with patch.dict(os.environ, {"BQI_PIPER_REMOTE_SELFTEST_ON_START": "true"}, clear=False):
            with patch("server.synthesize_piper", side_effect=RuntimeError("piper_tts_service_unavailable")):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    server.run_optional_piper_remote_selftest()
                self.assertIn("PIPER_REMOTE_SELFTEST_FAILED", output.getvalue())


if __name__ == "__main__":
    unittest.main()
