import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.build_source_evidence_review import build_review_package


class BuildSourceEvidenceReviewTests(unittest.TestCase):
    def test_builds_unapproved_pair_from_intake_and_asr(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "transcripts").mkdir()
            (root / "translations").mkdir()
            assets = []
            for fmt, vid in (("long", "1234567890"), ("short", "9876543210")):
                filename = f"{fmt}.mp4"
                media = root / filename
                media.write_bytes(f"test media {fmt}".encode())
                assets.append({
                    "format": fmt, "platform": "Douyin", "filename": filename,
                    "size_bytes": media.stat().st_size,
                    "sha256": hashlib.sha256(media.read_bytes()).hexdigest(),
                    "source_url": f"https://www.douyin.com/video/{vid}",
                    "source_video_id": vid,
                    "download_authorization_basis": "Creator written permission",
                    "production_use_approved": True,
                })
                rows = [{"start": i * 2, "end": i * 2 + 1, "text_zh": f"中文台词{i}", "speaker": "SPEAKER_00", "speaker_assignment": "audio_diarization_pending_visual_identity_review"} for i in range(6)]
                (root / "transcripts" / f"{fmt}.transcript.zh.json").write_text(
                    json.dumps({"segments": rows}, ensure_ascii=False), encoding="utf-8"
                )
                translated = [{"start": i * 2, "end": i * 2 + 1, "text_vi": f"Lời thoại {i}"} for i in range(6)]
                (root / "translations" / f"{fmt}.bilingual.zh-vi.json").write_text(
                    json.dumps({"segments": translated}, ensure_ascii=False), encoding="utf-8"
                )
            (root / "douyin-intake-manifest.json").write_text(json.dumps({
                "source_policy": "douyin_only",
                "status": "downloaded_two_distinct_sources",
                "rights_confirmation": "operator_attested_for_this_manual_run",
                "production_use_approved": True,
                "assets": assets,
            }), encoding="utf-8")
            package = build_review_package(root)
            self.assertEqual(package["long_video_source"]["source_video_id"], "1234567890")
            self.assertEqual(package["short_video_source"]["source_video_id"], "9876543210")
            self.assertTrue(package["long_video_source"]["download_authorized"])
            self.assertEqual(package["long_video_source"]["rights_attestation_status"],
                             "operator_attested_not_independently_verified")
            self.assertFalse(package["long_video_source"]["human_visual_reviewed"])
            self.assertFalse(package["long_video_source"]["content_verified"])
            self.assertEqual(package["long_video_source"]["translation_metadata"]["status"],
                             "machine_translated_pending_human_review")
            self.assertEqual(len(package["short_video_source"]["segments"]), 6)
            cue = package["long_video_source"]["segments"][1]
            self.assertEqual(cue["start_seconds"], 2.0)
            self.assertEqual(cue["end_seconds"], 3.0)
            self.assertEqual(cue["speaker"], "SPEAKER_00")

            intake_path = root / "douyin-intake-manifest.json"
            intake = json.loads(intake_path.read_text(encoding="utf-8"))
            intake["assets"][0]["source_url"] = "https://not-douyin.example/video/1234567890"
            intake_path.write_text(json.dumps(intake), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "public HTTPS Douyin URL"):
                build_review_package(root)

            intake["assets"][0]["source_url"] = "https://www.douyin.com/video/1111111111"
            intake_path.write_text(json.dumps(intake), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "source video ID does not match the URL"):
                build_review_package(root)

            intake["assets"][0]["source_url"] = "https://www.douyin.com/video/1234567890"
            intake["assets"][0]["platform"] = "Bilibili"
            intake_path.write_text(json.dumps(intake), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "platform must be Douyin"):
                build_review_package(root)

            intake["assets"][0]["platform"] = "Douyin"
            intake["assets"][0]["production_use_approved"] = False
            intake_path.write_text(json.dumps(intake), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "approval conflicts"):
                build_review_package(root)

            intake["assets"][0]["production_use_approved"] = True
            intake["rights_confirmation"] = "not_confirmed"
            intake_path.write_text(json.dumps(intake), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "explicit operator rights attestation"):
                build_review_package(root)


    def test_internal_review_manifest_never_becomes_reuse_authorized(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "transcripts").mkdir()
            assets = []
            for fmt, vid in (("long", "1234567890"), ("short", "9876543210")):
                filename = f"{fmt}.mp4"
                media = root / filename
                media.write_bytes(f"internal review {fmt}".encode())
                assets.append({
                    "format": fmt, "platform": "Douyin", "filename": filename,
                    "size_bytes": media.stat().st_size,
                    "sha256": hashlib.sha256(media.read_bytes()).hexdigest(),
                    "source_url": f"https://www.douyin.com/video/{vid}",
                    "source_video_id": vid,
                    "download_authorization_basis":
                        "operator-instructed internal review only; creator reuse rights unverified; no publication",
                    "production_use_approved": False,
                })
                rows = [{"start": i * 2, "end": i * 2 + 1, "text_zh": f"中文台词{i}"} for i in range(6)]
                (root / "transcripts" / f"{fmt}.transcript.zh.json").write_text(
                    json.dumps({"segments": rows}, ensure_ascii=False), encoding="utf-8"
                )
            (root / "douyin-intake-manifest.json").write_text(json.dumps({
                "source_policy": "douyin_only",
                "status": "downloaded_two_distinct_sources",
                "rights_confirmation": "not_confirmed_internal_review_only",
                "production_use_approved": False,
                "assets": assets,
            }), encoding="utf-8")
            package = build_review_package(root)
            self.assertFalse(package["long_video_source"]["download_authorized"])
            self.assertFalse(package["short_video_source"]["download_authorized"])
            self.assertEqual(package["long_video_source"]["rights_attestation_status"],
                             "not_authorized_or_internal_review_only")


    def test_rejects_manifest_when_downloaded_mp4_hash_does_not_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "transcripts").mkdir()
            assets = []
            for fmt, vid in (("long", "1234567890"), ("short", "9876543210")):
                media = root / f"{fmt}.mp4"
                media.write_bytes(f"valid {fmt}".encode())
                assets.append({
                    "format": fmt, "platform": "Douyin", "filename": media.name,
                    "source_url": f"https://www.douyin.com/video/{vid}",
                    "source_video_id": vid,
                    "size_bytes": media.stat().st_size,
                    "sha256": hashlib.sha256(b"not-the-file").hexdigest(),
                })
                rows = [{"start": i, "end": i + 0.5, "text_zh": f"中文{i}"} for i in range(6)]
                (root / "transcripts" / f"{fmt}.transcript.zh.json").write_text(
                    json.dumps({"segments": rows}, ensure_ascii=False), encoding="utf-8"
                )
            (root / "douyin-intake-manifest.json").write_text(json.dumps({
                "source_policy": "douyin_only",
                "status": "downloaded_two_distinct_sources",
                "assets": assets,
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                build_review_package(root)

    def test_rejects_duplicate_format_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "douyin-intake-manifest.json").write_text(json.dumps({
                "source_policy": "douyin_only",
                "status": "downloaded_two_distinct_sources",
                "assets": [{"format": "long", "filename": "long.mp4"}, {"format": "long", "filename": "long.mp4"}],
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "exactly one long and one short"):
                build_review_package(root)


if __name__ == "__main__":
    unittest.main()
