from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bqi_agent.youtube_upload import upload_approved_plan_item
from bqi_agent.editorial_approval import scripts_sha256


class YouTubeUploadGateTests(unittest.TestCase):
    def _approved_package(self, root: Path, *, include_footage: bool = True):
        production = root / "production"
        production.mkdir(exist_ok=True)
        script = {
            "status": "approved",
            "working_title": "Test video",
            "beats": [{"time": "00:00-00:05"}],
            "approval": {
                "approval_method": "automated_quality_gate",
                "passed": True,
                "checks": {"title": True, "content": True},
            },
        }
        plan = root / "plan.json"
        plan_data = {"ideas": [{"rank": 1, "scripts": {"short_video": script}}]}
        plan.write_text(json.dumps(plan_data), encoding="utf-8")
        manifest = production / "idea-01-short-manifest.json"
        # Deliberately no rights_preflight, rights_review, or owner confirmation flag.
        manifest.write_text(json.dumps({
            "voice_provider": "VieNeu-TTS v3 Turbo (Thái Sơn)",
            "attributions": [],
            "voice_render": {"mode": "speaker_mapped", "speaker_voice_map": {"Nhân vật A": "Mai Anh"}, "unmapped_speakers_using_default_voice": []},
            "script_sha256": scripts_sha256(plan_data["ideas"][0]["scripts"]),
            "publishing_status": "disabled",
        }), encoding="utf-8")
        video = production / "idea-01-short" / "preview-short.mp4"
        video.parent.mkdir(parents=True, exist_ok=True)
        video.write_bytes(b"mp4")
        video.with_suffix(".qc.json").write_text(
            json.dumps({"passed_preview_technical_qc": True}), encoding="utf-8"
        )
        if include_footage:
            clip = video.parent / "footage-01.mp4"
            clip.write_bytes(b"clip")
            (video.parent / "stock-footage-manifest.json").write_text(json.dumps({
                "asset_origin": "licensed_stock_video_api",
                "downloaded_count": 1,
                "files": [str(clip)],
                "assets": [{
                    "provider": "Pixabay",
                    "license": "Pixabay Content License",
                    "source_url": "https://pixabay.com/videos/example/",
                    "creator": "Contributor",
                }],
            }), encoding="utf-8")
        return plan, video, manifest

    def test_blocks_unapproved_script_before_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = root / "plan.json"
            plan.write_text(json.dumps({"ideas": [{
                "rank": 1,
                "scripts": {"short_video": {"status": "draft_needs_editorial_review", "working_title": "Test"}}
            }]}), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "automated_quality_gate"):
                upload_approved_plan_item(plan, 1, "short", root / "video.mp4")

    def test_blocks_missing_real_footage_even_if_script_is_approved(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, video, _ = self._approved_package(Path(tmp), include_footage=False)
            with self.assertRaisesRegex(RuntimeError, "footage thật"):
                upload_approved_plan_item(plan, 1, "short", video, environ={})

    def test_blocks_upload_without_character_specific_voice_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, video, manifest = self._approved_package(Path(tmp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["voice_render"]["mode"] = "single_default_voice"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "voice preset riêng"):
                upload_approved_plan_item(plan, 1, "short", video, environ={})

    def test_upload_does_not_require_copyright_confirmation_or_rights_preflight(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, video, manifest = self._approved_package(Path(tmp))
            expected = {
                "video_id": "video123",
                "url": "https://www.youtube.com/watch?v=video123",
                "privacy_status": "private",
                "upload_status": "uploaded",
            }
            with patch("bqi_agent.youtube_upload.upload_video", return_value=expected) as upload:
                result = upload_approved_plan_item(plan, 1, "short", video, environ={
                    "YOUTUBE_CLIENT_ID": "client",
                    "YOUTUBE_CLIENT_SECRET": "secret",
                    "YOUTUBE_REFRESH_TOKEN": "refresh",
                })
            self.assertEqual(result, expected)
            upload.assert_called_once()
            saved = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(saved["publishing_status"], "uploaded")
            self.assertEqual(saved["youtube_video_id"], "video123")


if __name__ == "__main__":
    unittest.main()
