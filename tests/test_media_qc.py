from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bqi_agent.media_qc import inspect_video, save_video_qc


class MediaQCTests(unittest.TestCase):
    def test_orientation_and_audio_are_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "short.mp4"
            video.write_bytes(b"mp4")
            payload = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920},
                    {"codec_type": "audio", "codec_name": "aac"}
                ],
                "format": {"duration": "48.5"}
            }
            class Result:
                returncode = 0
                stdout = json.dumps(payload)
                stderr = ""
            with patch("bqi_agent.media_qc.subprocess.run", return_value=Result()):
                report = inspect_video(video, "short")
            self.assertTrue(report["passed_preview_technical_qc"])
            self.assertEqual(report["duration_seconds"], 48.5)

    def test_silent_preview_fails_audio_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "long.mp4"
            video.write_bytes(b"mp4")
            payload = {
                "streams": [{"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080}],
                "format": {"duration": "360"}
            }
            class Result:
                returncode = 0
                stdout = json.dumps(payload)
                stderr = ""
            with patch("bqi_agent.media_qc.subprocess.run", return_value=Result()):
                report = inspect_video(video, "long")
            self.assertFalse(report["passed_preview_technical_qc"])
            self.assertFalse(report["checks"]["has_audio"])


if __name__ == "__main__":
    unittest.main()
