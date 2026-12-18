from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.release_audit import build_release_audit, write_report
from bqi_agent.editorial_approval import scripts_sha256


class ReleaseAuditTests(unittest.TestCase):
    def _package(self, root: Path, *, approved: bool = False, include_footage: bool = True,
                 use_stock_manifest: bool = False):
        plan = root / "plan.json"
        scripts = {
            "source_evidence": {
                "long_video_source": {"source_url": "https://www.douyin.com/video/1111111111", "source_video_id": "1111111111"},
                "short_video_source": {"source_url": "https://www.douyin.com/video/2222222222", "source_video_id": "2222222222"},
            },
            "long_video": {"status": "approved" if approved else "draft_needs_editorial_review",
                           "sections": [{"time": "00:00-00:05"}]},
            "short_video": {"status": "approved" if approved else "draft_needs_editorial_review",
                            "beats": [{"time": "00:00-00:05"}]},
        }
        digest = scripts_sha256(scripts)
        for key in ("long_video", "short_video"):
            scripts[key]["approval"] = {
                "approval_method": "hash_bound_human_editorial_review" if approved else "human_review_required",
                "passed": approved,
                "reviewer": "BQI editorial reviewer" if approved else "",
                "approved_at": "2026-12-03T10:00:00+09:00" if approved else "",
                "script_sha256": digest,
                "checks": {
                    "source_evidence_verified": approved,
                    "script_uses_source_terms": approved,
                    "reviewer_and_timestamp_present": approved,
                    "both_formats_reviewed": approved,
                    "all_checks_passed": approved,
                },
            }
        plan.write_text(json.dumps({"ideas": [{
            "rank": 1,
            "source_content_verified": True,
            "production_mode": "source_led_verified",
            "scripts": scripts,
        }]}), encoding="utf-8")
        (root / "config.json").write_text(json.dumps({"publishing": {"enabled": True}}), encoding="utf-8")
        prod = root / "production"
        for fmt in ("long", "short"):
            folder = prod / f"idea-01-{fmt}"
            folder.mkdir(parents=True)
            (folder / f"preview-{fmt}.mp4").write_bytes(b"video")
            source_clip = folder / "authorized-source.mp4"
            source_clip.write_bytes(b"source-long" if fmt == "long" else b"source-short")
            (prod / f"idea-01-{fmt}-manifest.json").write_text(
                json.dumps({
                    "copyright_confirmation": "disabled_by_owner_configuration",
                    **({"source_video_metadata": {
                        "status": "downloaded",
                        "source_url": "https://www.douyin.com/video/1111111111" if fmt == "long" else "https://www.douyin.com/video/2222222222",
                        "local_path": str(source_clip),
                        "file_size_bytes": source_clip.stat().st_size,
                        "sha256": __import__("hashlib").sha256(source_clip.read_bytes()).hexdigest(),
                        "authorization_basis": "Creator written permission",
                        "production_use_approved": True,
                        "video_id": "1111111111" if fmt == "long" else "2222222222",
                    }} if include_footage else {}),
                    "voice_provider": "VieNeu-TTS v3 Turbo (Thái Sơn)",
                    "voice_render": {
                        "mode": "speaker_mapped",
                        "speaker_voice_map": {"Nhân vật A": "Mai Anh"},
                        "unmapped_speakers_using_default_voice": [],
                    },
                    "script_sha256": digest,
                }), encoding="utf-8"
            )
            (folder / f"preview-{fmt}.qc.json").write_text(json.dumps({
                "passed_preview_technical_qc": True,
                "checks": {"has_audio": True, "has_embedded_subtitles": True},
            }), encoding="utf-8")
            manifest_name = "stock-footage-manifest.json" if use_stock_manifest else "visuals-manifest.json"
            visuals_path = folder / manifest_name
            if include_footage:
                clip = folder / "real-footage.mp4"
                clip.write_bytes(b"clip")
                visuals_path.write_text(json.dumps({
                    "asset_origin": "licensed_stock_video_api",
                    "downloaded_count": 1,
                    "files": [str(clip)],
                    "assets": [{
                        "provider": "Pixabay",
                        "license": "Pixabay Content License",
                        "source_url": "https://pixabay.com/videos/test-123/",
                    }],
                }), encoding="utf-8")
        return plan, root / "config.json"

    def test_draft_scripts_block_release_even_if_technical_checks_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, config = self._package(Path(tmp))
            env = {name: "configured" for name in (
                "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"
            )}
            env["BQI_ALLOW_PUBLIC_UPLOAD"] = "YES"
            report = build_release_audit(plan, config, env)
            self.assertFalse(report["publish_private_ready"])
            self.assertFalse(report["publish_public_ready"])
            self.assertTrue(any("chưa qua cổng duyệt chất lượng" in x for x in report["reasons"]))

    def test_all_gates_can_pass_for_private_but_public_needs_explicit_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, config = self._package(Path(tmp), approved=True, use_stock_manifest=True)
            env = {name: "configured" for name in (
                "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"
            )}
            report = build_release_audit(plan, config, env)
            self.assertTrue(report["publish_private_ready"])
            self.assertFalse(report["formats"]["long"]["copyright_confirmation_required"])
            self.assertTrue(report["formats"]["long"]["real_footage_present"])
            self.assertTrue(report["formats"]["long"]["speaker_mapping_passed"])
            self.assertFalse(report["publish_public_ready"])

    def test_selected_format_audit_is_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, config = self._package(Path(tmp), approved=True)
            short_qc = Path(tmp) / "production/idea-01-short/preview-short.qc.json"
            short_qc.write_text(json.dumps({
                "passed_preview_technical_qc": False,
                "checks": {"has_audio": False, "has_embedded_subtitles": False},
            }), encoding="utf-8")
            env = {name: "configured" for name in (
                "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"
            )}
            env["BQI_PUBLISH_FORMAT"] = "long"
            report = build_release_audit(plan, config, env)
            self.assertTrue(report["publish_private_ready"])
            self.assertEqual(set(report["formats"]), {"long"})
            env["BQI_PUBLISH_FORMAT"] = "short"
            short_report = build_release_audit(plan, config, env)
            self.assertFalse(short_report["publish_private_ready"])
            self.assertEqual(set(short_report["formats"]), {"short"})

    def test_automated_quality_gate_can_pass_release_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, config = self._package(Path(tmp), approved=True)
            value = json.loads(plan.read_text(encoding="utf-8"))
            for fmt in ("long_video", "short_video"):
                value["ideas"][0]["scripts"][fmt]["approval"]["approval_method"] = "automated_quality_gate"
                value["ideas"][0]["scripts"][fmt]["approval"]["reviewer"] = "BQI automated quality gate v1"
            plan.write_text(json.dumps(value), encoding="utf-8")
            env = {name: "configured" for name in (
                "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"
            )}
            report = build_release_audit(plan, config, env)
            self.assertTrue(report["publish_private_ready"])

    def test_missing_original_source_blocks_private_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, config = self._package(Path(tmp), approved=True, include_footage=False)
            env = {name: "configured" for name in (
                "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"
            )}
            report = build_release_audit(plan, config, env)
            self.assertFalse(report["publish_private_ready"])
            self.assertFalse(report["formats"]["short"]["real_footage_present"])
            self.assertTrue(any("thiếu footage thật" in reason for reason in report["reasons"]))


    def test_manifest_source_video_id_must_match_approved_source_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, config = self._package(Path(tmp), approved=True)
            manifest_path = Path(tmp) / "production/idea-01-short-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["source_video_metadata"]["video_id"] = "9999999999"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            env = {name: "configured" for name in (
                "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"
            )}
            report = build_release_audit(plan, config, env)
            self.assertFalse(report["publish_private_ready"])
            self.assertFalse(report["formats"]["short"]["real_footage_present"])
            self.assertTrue(any("thiếu footage thật" in reason for reason in report["reasons"]))

    def test_source_without_production_use_approval_blocks_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, config = self._package(Path(tmp), approved=True)
            production = Path(tmp) / "production"
            for fmt in ("long", "short"):
                path = production / f"idea-01-{fmt}-manifest.json"
                manifest = json.loads(path.read_text(encoding="utf-8"))
                manifest["source_video_metadata"]["production_use_approved"] = False
                path.write_text(json.dumps(manifest), encoding="utf-8")
            env = {name: "configured" for name in (
                "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"
            )}
            report = build_release_audit(plan, config, env)
            self.assertFalse(report["publish_private_ready"])
            self.assertFalse(report["formats"]["long"]["real_footage_present"])
            self.assertTrue(any("thiếu footage thật" in reason for reason in report["reasons"]))

    def test_missing_source_authorization_basis_blocks_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, config = self._package(Path(tmp), approved=True)
            production = Path(tmp) / "production"
            for fmt in ("long", "short"):
                path = production / f"idea-01-{fmt}-manifest.json"
                manifest = json.loads(path.read_text(encoding="utf-8"))
                manifest["source_video_metadata"]["authorization_basis"] = ""
                path.write_text(json.dumps(manifest), encoding="utf-8")
            env = {name: "configured" for name in (
                "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"
            )}
            report = build_release_audit(plan, config, env)
            self.assertFalse(report["publish_private_ready"])
            self.assertFalse(report["formats"]["long"]["real_footage_present"])

    def test_source_file_hash_must_match_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, config = self._package(Path(tmp), approved=True)
            source_clip = Path(tmp) / "production/idea-01-long/authorized-source.mp4"
            source_clip.write_bytes(b"tampered-source")
            env = {name: "configured" for name in (
                "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"
            )}
            report = build_release_audit(plan, config, env)
            self.assertFalse(report["publish_private_ready"])
            self.assertFalse(report["formats"]["long"]["real_footage_present"])

    def test_long_and_short_must_have_distinct_source_content_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, config = self._package(Path(tmp), approved=True)
            shared_bytes = b"same-source-content"
            for fmt in ("long", "short"):
                source_clip = Path(tmp) / f"production/idea-01-{fmt}/authorized-source.mp4"
                source_clip.write_bytes(shared_bytes)
                manifest_path = Path(tmp) / f"production/idea-01-{fmt}-manifest.json"
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["source_video_metadata"]["file_size_bytes"] = len(shared_bytes)
                manifest["source_video_metadata"]["sha256"] = __import__("hashlib").sha256(shared_bytes).hexdigest()
                manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            env = {name: "configured" for name in (
                "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"
            )}
            report = build_release_audit(plan, config, env)
            self.assertFalse(report["publish_private_ready"])
            self.assertTrue(any("hai tệp nguồn có SHA-256 khác nhau" in reason for reason in report["reasons"]))

    def test_report_files_are_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, config = self._package(Path(tmp))
            report = build_release_audit(plan, config, {})
            json_path, md_path = write_report(report, Path(tmp) / "reports")
            self.assertTrue(json_path.is_file())
            self.assertTrue(md_path.is_file())


if __name__ == "__main__":
    unittest.main()
