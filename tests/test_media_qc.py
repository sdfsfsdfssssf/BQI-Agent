from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bqi_agent.media_qc import inspect_video


class MediaQCTests(unittest.TestCase):
    def test_orientation_audio_and_subtitle_packet_end_are_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "short.mp4"
            video.write_bytes(b"mp4")
            payload = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920},
                    {"codec_type": "audio", "codec_name": "aac", "duration": "48.5"},
                    {"codec_type": "subtitle", "codec_name": "mov_text", "duration": "46.0"}
                ],
                "format": {"duration": "48.5"}
            }
            packets = {"packets": [
                {"pts_time": "46.0", "duration_time": "2.5"}
            ]}
            class Result:
                returncode = 0
                stderr = ""
            def fake_run(*args, **kwargs):
                result = Result()
                result.stdout = json.dumps(payload if "-show_streams" in args[0] else packets)
                return result
            with patch("bqi_agent.media_qc.subprocess.run", side_effect=fake_run):
                report = inspect_video(video, "short")
            self.assertTrue(report["passed_preview_technical_qc"])
            self.assertEqual(report["duration_seconds"], 48.5)
            self.assertEqual(report["file_size_bytes"], video.stat().st_size)
            self.assertEqual(report["sha256"], hashlib.sha256(video.read_bytes()).hexdigest())
            self.assertEqual(report["subtitle_duration_seconds"], 48.5)
            self.assertTrue(report["checks"]["resolution_matches_render_target"])
            self.assertTrue(report["checks"]["audio_duration_matches_video"])
            self.assertTrue(report["checks"]["subtitle_duration_matches_video"])

    def test_silent_preview_and_missing_subtitle_fail(self):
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
            self.assertFalse(report["checks"]["has_embedded_subtitles"])
            self.assertFalse(report["checks"]["subtitle_duration_matches_video"])


    def test_short_below_render_target_resolution_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "short.mp4"
            video.write_bytes(b"mp4")
            payload = {"streams": [{"codec_type": "video", "codec_name": "h264", "width": 720, "height": 1280}], "format": {"duration": "10"}}
            class Result:
                returncode = 0
                stderr = ""
                stdout = json.dumps(payload)
            with patch("bqi_agent.media_qc.subprocess.run", return_value=Result()):
                report = inspect_video(video, "short")
            self.assertFalse(report["checks"]["resolution_matches_render_target"])
            self.assertFalse(report["passed_preview_technical_qc"])

if __name__ == "__main__":
    unittest.main()
