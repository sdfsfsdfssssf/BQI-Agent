import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import media_pipeline


class MediaPipelineTests(unittest.TestCase):
    def test_asset_id_rejects_path_traversal(self):
        with self.assertRaisesRegex(ValueError, "invalid_asset_id"):
            media_pipeline.asset_path("../secret", "video")

    def test_asset_path_requires_existing_file_inside_media_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            asset_id = "a" * 24
            (root / (asset_id + ".mp4")).write_bytes(b"not-a-real-video")
            with patch.object(media_pipeline, "MEDIA_ROOT", root):
                self.assertEqual(media_pipeline.asset_path(asset_id, "video"), root / (asset_id + ".mp4"))
                with self.assertRaisesRegex(ValueError, "asset_not_found"):
                    media_pipeline.asset_path("b" * 24, "video")

    def test_validate_rendered_media_accepts_clean_1080x1920_h264_aac(self):
        info = {"format": {"duration": "12.5"}, "streams": [
            {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920, "pix_fmt": "yuv420p"},
            {"codec_type": "audio", "codec_name": "aac", "duration": "12.5"}
        ]}
        report = media_pipeline.validate_rendered_media(info)
        self.assertTrue(report["passed"])
        self.assertEqual(report["resolution"], "1080x1920")
        self.assertEqual(report["subtitle_streams"], 0)

    def test_validate_rendered_media_rejects_missing_audio(self):
        info = {"format": {"duration": "12.5"}, "streams": [
            {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920, "pix_fmt": "yuv420p"}
        ]}
        with self.assertRaisesRegex(ValueError, "rendered_audio_stream_missing"):
            media_pipeline.validate_rendered_media(info)

    def test_validate_rendered_media_rejects_subtitle_stream(self):
        info = {"format": {"duration": "12.5"}, "streams": [
            {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920, "pix_fmt": "yuv420p"},
            {"codec_type": "audio", "codec_name": "aac", "duration": "12.5"},
            {"codec_type": "subtitle", "codec_name": "mov_text"}
        ]}
        with self.assertRaisesRegex(ValueError, "rendered_subtitle_stream_present"):
            media_pipeline.validate_rendered_media(info)

    def test_validate_rendered_media_rejects_wrong_resolution(self):
        info = {"format": {"duration": "12.5"}, "streams": [
            {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080, "pix_fmt": "yuv420p"},
            {"codec_type": "audio", "codec_name": "aac", "duration": "12.5"}
        ]}
        with self.assertRaisesRegex(ValueError, "rendered_resolution_invalid"):
            media_pipeline.validate_rendered_media(info)

    def test_inspect_rendered_video_rejects_invalid_job_id(self):
        with self.assertRaisesRegex(ValueError, "invalid_render_job_id"):
            media_pipeline.inspect_rendered_video("../secret")

    def test_render_requires_complete_manual_rights_approval_before_processing(self):
        with self.assertRaisesRegex(ValueError, "rights_evidence_incomplete"):
            media_pipeline.render_vertical_video({}, "c" * 12)

    def test_render_requires_explicit_manual_approval(self):
        payload = {"rights_evidence": {
            "rights_owner": "Studio", "commercial_use": "yes",
            "derivative_use": "yes", "proof_reference": "contract-001",
            "reviewed_by": "Rights manager", "manual_approval": False
        }}
        with self.assertRaisesRegex(ValueError, "manual_rights_approval_required"):
            media_pipeline.render_vertical_video(payload, "c" * 12)


if __name__ == "__main__":
    unittest.main()
