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

    def test_upload_size_limits_are_enforced_server_side(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clips = [root / f"clip-{i}.mp4" for i in range(3)]
            for clip in clips:
                with clip.open("wb") as handle:
                    handle.truncate(41 * 1024 * 1024)
            audio = root / "voice.wav"
            audio.write_bytes(b"wav")
            with self.assertRaisesRegex(ValueError, "video_assets_total_size_exceeded"):
                media_pipeline.validate_asset_sizes(clips, audio)

    def test_single_video_and_audio_size_limits_are_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clip = root / "oversized.mp4"
            with clip.open("wb") as handle:
                handle.truncate(51 * 1024 * 1024)
            audio = root / "voice.wav"
            audio.write_bytes(b"wav")
            with self.assertRaisesRegex(ValueError, "video_asset_size_invalid"):
                media_pipeline.validate_asset_sizes([clip], audio)
            clip.write_bytes(b"mp4")
            with audio.open("wb") as handle:
                handle.truncate(16 * 1024 * 1024)
            with self.assertRaisesRegex(ValueError, "audio_asset_size_invalid"):
                media_pipeline.validate_asset_sizes([clip], audio)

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

    def test_render_rejects_more_than_eight_video_scenes(self):
        payload = {"rights_evidence": {
            "rights_owner": "Studio", "commercial_use": "yes",
            "derivative_use": "yes", "proof_reference": "contract-001",
            "reviewed_by": "Rights manager", "manual_approval": True
        }, "video_asset_ids": ["a" * 24] * 9, "audio_asset_id": "b" * 24}
        with self.assertRaisesRegex(ValueError, "video_scene_count_must_be_1_to_8"):
            media_pipeline.render_vertical_video(payload, "c" * 12)

    def test_render_rejects_duplicate_video_scene_ids(self):
        payload = {"rights_evidence": {
            "rights_owner": "Studio", "commercial_use": "yes",
            "derivative_use": "yes", "proof_reference": "contract-001",
            "reviewed_by": "Rights manager", "manual_approval": True
        }, "video_asset_ids": ["a" * 24, "a" * 24], "audio_asset_id": "b" * 24}
        with self.assertRaisesRegex(ValueError, "invalid_video_scene_asset_ids"):
            media_pipeline.render_vertical_video(payload, "c" * 12)

    def test_render_concatenates_multiple_video_scenes_with_one_voiceover(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "exports"
            video_paths = [root / "scene1.mp4", root / "scene2.mp4"]
            audio_path = root / "voice.wav"
            for video_path in video_paths:
                video_path.write_bytes(b"video")
            audio_path.write_bytes(b"audio")
            video_info = {"streams": [{"codec_type": "video"}]}
            audio_info = {"streams": [{"codec_type": "audio"}]}
            output_info = {"format": {"duration": "8.0"}, "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920, "pix_fmt": "yuv420p"},
                {"codec_type": "audio", "codec_name": "aac", "duration": "8.0"}
            ]}
            probes = iter([video_info, video_info, audio_info, output_info])
            commands = []
            def fake_run(command, **kwargs):
                commands.append(command)
                Path(command[-1]).write_bytes(b"rendered-video")
                return subprocess.CompletedProcess(command, 0, "", "")
            evidence = {
                "rights_owner": "Studio", "commercial_use": "yes",
                "derivative_use": "yes", "proof_reference": "contract-001",
                "reviewed_by": "Rights manager", "manual_approval": True
            }
            with patch.object(media_pipeline, "asset_path", side_effect=video_paths + [audio_path]), \
                 patch.object(media_pipeline, "OUTPUT_ROOT", output_root), \
                 patch.object(media_pipeline, "probe_media", side_effect=lambda *_: next(probes)), \
                 patch.object(media_pipeline.shutil, "which", return_value="/usr/bin/ffmpeg"), \
                 patch.object(media_pipeline.subprocess, "run", side_effect=fake_run):
                result = media_pipeline.render_vertical_video({
                    "video_asset_ids": ["a" * 24, "b" * 24],
                    "audio_asset_id": "c" * 24,
                    "rights_evidence": evidence
                }, "d" * 12)
            self.assertEqual(result["scene_count"], 2)
            self.assertEqual(result["status"], "rendered_not_published")
            command = commands[0]
            self.assertIn("concat=n=2:v=1:a=0", command[command.index("-filter_complex") + 1])
            self.assertEqual(command.count("-i"), 3)


if __name__ == "__main__":
    unittest.main()
