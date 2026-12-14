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
                assets.append({
                    "format": fmt, "filename": filename,
                    "source_url": f"https://www.douyin.com/video/{vid}",
                    "source_video_id": vid,
                    "download_authorization_basis": "Owned content",
                })
                rows = [{"start": i * 2, "end": i * 2 + 1, "text_zh": f"中文台词{i}"} for i in range(6)]
                (root / "transcripts" / f"{fmt}.transcript.zh.json").write_text(
                    json.dumps({"segments": rows}, ensure_ascii=False), encoding="utf-8"
                )
                translated = [{"start": i * 2, "end": i * 2 + 1, "text_vi": f"Lời thoại {i}"} for i in range(6)]
                (root / "translations" / f"{fmt}.bilingual.zh-vi.json").write_text(
                    json.dumps({"segments": translated}, ensure_ascii=False), encoding="utf-8"
                )
            (root / "douyin-intake-manifest.json").write_text(json.dumps({
                "source_policy": "douyin_only", "assets": assets,
            }), encoding="utf-8")
            package = build_review_package(root)
            self.assertEqual(package["long_video_source"]["source_video_id"], "1234567890")
            self.assertEqual(package["short_video_source"]["source_video_id"], "9876543210")
            self.assertFalse(package["long_video_source"]["human_visual_reviewed"])
            self.assertFalse(package["long_video_source"]["content_verified"])
            self.assertEqual(package["long_video_source"]["translation_metadata"]["status"],
                             "machine_translated_pending_human_review")
            self.assertEqual(len(package["short_video_source"]["segments"]), 6)


if __name__ == "__main__":
    unittest.main()
