import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from piper_service.server import audio_response_headers


class PiperServiceHeaderTests(unittest.TestCase):
    def test_audio_headers_are_ascii_safe_and_exclude_localized_voice_names(self):
        headers = audio_response_headers({
            "voice_id": 4,
            "voice_name": "Yến Nhi · Nam · Nữ",
            "provider": "Piper v3 Vietnamese",
            "sample_rate": 22050,
            "duration_seconds": 3.91,
            "file_size_bytes": 172588,
        })
        self.assertEqual(headers["X-BQI-Voice-ID"], "4")
        self.assertEqual(headers["X-BQI-Sample-Rate"], "22050")
        self.assertEqual(headers["X-BQI-Duration-Seconds"], "3.91")
        self.assertEqual(headers["X-BQI-File-Size-Bytes"], "172588")
        self.assertTrue(all(value.isascii() for value in headers.values()))
        self.assertNotIn("voice_name", str(headers))


if __name__ == "__main__":
    unittest.main()
