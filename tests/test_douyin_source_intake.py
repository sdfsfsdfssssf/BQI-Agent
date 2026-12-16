import argparse
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.douyin_source_intake import ingest_pair, validate_input
from scripts.validate_source_evidence import validate_source_evidence
from bqi_agent.source_downloader import _validate_evidence


class DouyinSourceIntakeTests(unittest.TestCase):
    def test_rejects_non_douyin_hosts(self):
        with self.assertRaisesRegex(ValueError, "chỉ nhận HTTPS Douyin"):
            validate_input("long", "https://www.bilibili.com/video/BV123456", "1234567890", True, "I own this")

    def test_accepts_official_douyin_subdomains(self):
        urls = [
            ("https://m.douyin.com/share/video/1234567890", "1234567890"),
            ("https://jingxuan.douyin.com/m/video/1234567891", "1234567891"),
            ("https://v.douyin.com/short-link", "1234567892"),
        ]
        for url, video_id in urls:
            with self.subTest(url=url):
                result = validate_input("source", url, video_id, False, "", review_only=True)
                self.assertEqual(result["source_video_id"], video_id)

    def test_rejects_lookalike_douyin_domains(self):
        for host in ("douyin.com.attacker.example", "notdouyin.com"):
            with self.subTest(host=host):
                with self.assertRaisesRegex(ValueError, "chỉ nhận HTTPS"):
                    validate_input("source", f"https://{host}/video/1234567890",
                                   "1234567890", False, "", review_only=True)

    def test_source_evidence_accepts_official_douyin_subdomains(self):
        def source(url, video_id):
            return {
                "source_url": url, "platform": "douyin", "source_video_id": video_id,
                "source_origin_status": "unknown", "footage_type": "animation",
                "creator_ai_label": "unknown", "human_visual_reviewed": True,
                "working_title_vi": "Một câu chuyện hoạt hình vui nhộn",
                "content_verified": True, "verification_method": "human visual review",
                "download_authorized": True, "download_authorization_basis": "creator permission",
                "segments": [
                    {"source_text": "你好", "vietnamese_translation": "Xin chào",
                     "visual_description": "Nhân vật chào nhau", "speaker": "Narrator"}
                    for _ in range(6)
                ],
                "translation_metadata": {"status": "human_reviewed"},
            }
        package = {
            "long_video_source": source("https://m.douyin.com/share/video/1234567890", "1234567890"),
            "short_video_source": source("https://jingxuan.douyin.com/m/video/1234567891", "1234567891"),
        }
        errors = validate_source_evidence(package)
        self.assertFalse([e for e in errors if "source_url" in e], errors)

    def test_downloader_accepts_official_douyin_subdomain_for_review_only(self):
        url = "https://jingxuan.douyin.com/m/video/1234567890"
        basis = "operator-instructed internal review only; creator reuse rights unverified; no publication"
        self.assertEqual(_validate_evidence({
            "source_url": url, "source_video_id": "1234567890",
            "internal_review_only": True, "download_authorization_basis": basis,
        }), url)

    def test_downloader_rejects_lookalike_domain(self):
        with self.assertRaisesRegex(ValueError, "link HTTPS Douyin"):
            _validate_evidence({
                "source_url": "https://douyin.com.attacker.example/video/1234567890",
                "source_video_id": "1234567890", "internal_review_only": True,
                "download_authorization_basis": "operator-instructed internal review only; creator reuse rights unverified; no publication",
            })

    def test_requires_explicit_rights_confirmation(self):
        with self.assertRaisesRegex(ValueError, "cần xác nhận có quyền"):
            validate_input("long", "https://www.douyin.com/video/1234567890", "1234567890", False, "I own this")

    def test_rejects_id_mismatch(self):
        with self.assertRaisesRegex(ValueError, "không khớp URL"):
            validate_input("long", "https://www.douyin.com/video/1234567890", "1234567891", True, "I own this")

    def test_validates_douyin_modal_id_query(self):
        accepted = validate_input(
            "long", "https://www.douyin.com/jingxuan?modal_id=1234567890",
            "1234567890", False, "", review_only=True,
        )
        self.assertEqual(accepted["source_video_id"], "1234567890")

    def test_rejects_douyin_modal_id_mismatch(self):
        with self.assertRaisesRegex(ValueError, "không khớp URL"):
            validate_input(
                "long", "https://www.douyin.com/jingxuan?modal_id=1234567890",
                "1234567891", False, "", review_only=True,
            )

    def test_rejects_duplicate_long_and_short_sources(self):
        args = argparse.Namespace(
            long_url="https://www.douyin.com/video/1234567890",
            long_id="1234567890",
            short_url="https://www.douyin.com/video/1234567890",
            short_id="1234567890",
            rights_confirmed=True,
            long_rights_basis="Owned by channel",
            short_rights_basis="Owned by channel",
            output_dir="unused",
        )
        with self.assertRaisesRegex(ValueError, "hai video Douyin khác nhau"):
            ingest_pair(args)

    def test_downloads_distinct_douyin_sources_and_writes_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            def fake_download(evidence, output_dir):
                folder = Path(output_dir)
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / "source.mp4"
                path.write_bytes(evidence["source_video_id"].encode())
                return {"local_path": str(path), "video_id": evidence["source_video_id"],
                        "duration_seconds": 42, "download_method": "test fake"}
            args = argparse.Namespace(
                long_url="https://www.douyin.com/video/1234567890",
                long_id="1234567890",
                short_url="https://www.douyin.com/video/9876543210",
                short_id="9876543210",
                rights_confirmed=True,
                long_rights_basis="Owned by channel",
                short_rights_basis="Creator permission documented",
                output_dir=tmp,
            )
            with patch("scripts.douyin_source_intake.download_source_video", side_effect=fake_download), \
                 patch("scripts.douyin_source_intake.validate_playable_douyin_content",
                       return_value={"duration_seconds": 42.0, "placeholder_ocr": "checked"}):
                manifest = ingest_pair(args)
            self.assertEqual(manifest["source_policy"], "douyin_only")
            self.assertEqual([x["filename"] for x in manifest["assets"]], ["long.mp4", "short.mp4"])
            self.assertNotEqual(manifest["assets"][0]["sha256"], manifest["assets"][1]["sha256"])
            self.assertTrue((Path(tmp) / "douyin-intake-manifest.json").is_file())

    def test_rejects_downloaded_video_id_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            def fake_download(evidence, output_dir):
                folder = Path(output_dir)
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / "source.mp4"
                path.write_bytes(b"wrong video")
                return {"local_path": str(path), "video_id": "1111111111"}
            args = argparse.Namespace(
                long_url="https://www.douyin.com/video/1234567890",
                long_id="1234567890",
                short_url="https://www.douyin.com/video/9876543210",
                short_id="9876543210",
                rights_confirmed=True,
                long_rights_basis="Owned by channel",
                short_rights_basis="Creator permission documented",
                output_dir=tmp,
            )
            with patch("scripts.douyin_source_intake.download_source_video", side_effect=fake_download):
                manifest = ingest_pair(args)
            self.assertEqual(manifest["status"], "failed")
            self.assertEqual(len(manifest["failures"]), 2)
            self.assertFalse((Path(tmp) / "long.mp4").exists())
            self.assertFalse((Path(tmp) / "short.mp4").exists())

    def test_continues_to_short_when_long_download_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            def fake_download(evidence, output_dir):
                if evidence["source_video_id"] == "1234567890":
                    raise RuntimeError("simulated long source failure")
                folder = Path(output_dir)
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / "source.mp4"
                path.write_bytes(b"valid short bytes")
                return {"local_path": str(path), "video_id": evidence["source_video_id"],
                        "duration_seconds": 18, "download_method": "test fake"}
            args = argparse.Namespace(
                long_url="https://www.douyin.com/video/1234567890", long_id="1234567890",
                short_url="https://www.douyin.com/video/9876543210", short_id="9876543210",
                rights_confirmed=False, long_rights_basis="", short_rights_basis="",
                review_only=True, output_dir=tmp,
            )
            with patch("scripts.douyin_source_intake.download_source_video", side_effect=fake_download) as mocked, \
                 patch("scripts.douyin_source_intake.validate_playable_douyin_content",
                       return_value={"duration_seconds": 18.0, "placeholder_ocr": "checked"}):
                manifest = ingest_pair(args)
            self.assertEqual(mocked.call_count, 2)
            self.assertEqual(manifest["status"], "partial")
            self.assertEqual([a["format"] for a in manifest["assets"]], ["short"])
            self.assertEqual(manifest["failures"][0]["format"], "long")
            self.assertTrue((Path(tmp) / "short.mp4").is_file())
            self.assertFalse((Path(tmp) / "long.mp4").exists())

    def test_review_only_records_unverified_rights(self):
        result = validate_input(
            "long", "https://www.douyin.com/video/1234567890", "1234567890",
            False, "", review_only=True,
        )
        self.assertFalse(result["download_authorized"])
        self.assertTrue(result["internal_review_only"])
        self.assertIn("rights unverified", result["download_authorization_basis"])


if __name__ == "__main__":
    unittest.main()
