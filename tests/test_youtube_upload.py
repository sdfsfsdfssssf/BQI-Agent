from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bqi_agent.youtube_upload import upload_approved_plan_item
from bqi_agent.editorial_approval import scripts_sha256


class YouTubeUploadGateTests(unittest.TestCase):
    def _approved_package(self, root: Path, *, include_footage: bool = True,
                          source_url: str = "https://www.douyin.com/video/123456789"):
        production = root / "production"
        production.mkdir(exist_ok=True)
        script = {
            "status": "approved",
            "working_title": "Test video",
            "beats": [{"time": "00:00-00:05"}],
        }
        scripts = {
            "short_video": script,
            "source_evidence": {
                "short_video_source": {
                    "source_url": source_url,
                    "source_video_id": "123456789",
                }
            },
        }
        digest = scripts_sha256(scripts)
        script["approval"] = {
            "approval_method": "hash_bound_human_editorial_review",
            "passed": True,
            "reviewer": "BQI reviewer",
            "approved_at": "2026-12-03T10:00:00+07:00",
            "script_sha256": digest,
            "checks": {"source_verified": True, "translation_checked": True},
        }
        plan = root / "plan.json"
        plan_data = {"ideas": [{"rank": 1, "scripts": scripts}]}
        plan.write_text(json.dumps(plan_data), encoding="utf-8")
        manifest = production / "idea-01-short-manifest.json"
        source = production / "source" / "source.mp4"
        source.parent.mkdir(parents=True, exist_ok=True)
        if include_footage:
            source.write_bytes(b"authorized source video")
        source_metadata = ({
            "status": "downloaded",
            "source_url": source_url,
            "video_id": "123456789",
            "local_path": str(source),
            "authorization_basis": "Creator written permission",
        } if include_footage else {})
        manifest.write_text(json.dumps({
            "source_video_metadata": source_metadata,
            "voice_provider": "VieNeu-TTS v3 Turbo (Thái Sơn)",
            "voice_render": {
                "mode": "speaker_mapped",
                "speaker_voice_map": {"Nhân vật A": "Mai Anh"},
                "unmapped_speakers_using_default_voice": [],
            },
            "script_sha256": digest,
            "publishing_status": "disabled",
        }), encoding="utf-8")
        video = production / "idea-01-short" / "preview-short.mp4"
        video.parent.mkdir(parents=True, exist_ok=True)
        video.write_bytes(b"mp4")
        video.with_suffix(".qc.json").write_text(json.dumps({
            "passed_preview_technical_qc": True,
            "checks": {"has_audio": True, "has_embedded_subtitles": True},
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
            with self.assertRaisesRegex(RuntimeError, "cổng duyệt chất lượng"):
                upload_approved_plan_item(plan, 1, "short", root / "video.mp4")

    def test_blocks_missing_original_source_even_if_script_is_approved(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, video, _ = self._approved_package(Path(tmp), include_footage=False)
            with self.assertRaisesRegex(RuntimeError, "video nguồn thực tế"):
                upload_approved_plan_item(plan, 1, "short", video, environ={})

    def test_blocks_non_douyin_source_even_with_valid_authorization(self):
        for source_url in (
            "https://www.bilibili.com/video/BV123",
            "https://www.youtube.com/watch?v=abc123",
            "https://douyin.com.evil.example/video/123",
        ):
            with self.subTest(source_url=source_url), tempfile.TemporaryDirectory() as tmp:
                plan, video, _ = self._approved_package(Path(tmp), source_url=source_url)
                with self.assertRaisesRegex(RuntimeError, "video nguồn thực tế"):
                    upload_approved_plan_item(plan, 1, "short", video, environ={})

    def test_blocks_manifest_source_url_or_id_mismatch_with_approved_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, video, manifest = self._approved_package(Path(tmp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["source_video_metadata"]["source_url"] = "https://www.douyin.com/video/987654321"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "URL/ID đã duyệt"):
                upload_approved_plan_item(plan, 1, "short", video, environ={})

        with tempfile.TemporaryDirectory() as tmp:
            plan, video, manifest = self._approved_package(Path(tmp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["source_video_metadata"]["video_id"] = "987654321"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "URL/ID đã duyệt"):
                upload_approved_plan_item(plan, 1, "short", video, environ={})

    def test_blocks_missing_source_authorization_basis(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, video, manifest = self._approved_package(Path(tmp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["source_video_metadata"]["authorization_basis"] = ""
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "căn cứ quyền tải/sử dụng"):
                upload_approved_plan_item(plan, 1, "short", video, environ={})

    def test_blocks_upload_without_character_specific_voice_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, video, manifest = self._approved_package(Path(tmp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["voice_render"]["mode"] = "single_default_voice"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "voice preset riêng"):
                upload_approved_plan_item(plan, 1, "short", video, environ={})

    def test_upload_uses_same_quality_gate_and_original_source_as_release_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, video, manifest = self._approved_package(Path(tmp))
            data = json.loads(plan.read_text(encoding="utf-8"))
            approval = data["ideas"][0]["scripts"]["short_video"]["approval"]
            approval["approval_method"] = "automated_quality_gate"
            approval["reviewer"] = "BQI automated quality gate v1"
            plan.write_text(json.dumps(data), encoding="utf-8")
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
