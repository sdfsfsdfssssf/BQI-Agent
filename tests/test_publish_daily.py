import json
import tempfile
import unittest
from pathlib import Path
from scripts.publish_daily import publish_daily

class PublishDailyTests(unittest.TestCase):
    def test_blocked_release_is_skipped_without_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "release-readiness.json").write_text(json.dumps({"publish_private_ready": False}))
            result = publish_daily(root, {})
            self.assertEqual(result["status"], "skipped")

    def test_passes_explicit_environment_to_uploader(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "release-readiness.json").write_text(json.dumps({
                "publish_private_ready": True, "publish_public_ready": False,
            }), encoding="utf-8")
            (root / "plan-2026-12-03.json").write_text(json.dumps({"ideas": [{"rank": 1}]}), encoding="utf-8")
            env = {
                "YOUTUBE_CLIENT_ID": "client",
                "YOUTUBE_CLIENT_SECRET": "secret",
                "YOUTUBE_REFRESH_TOKEN": "refresh",
            }
            with patch("scripts.publish_daily.upload_approved_plan_item", return_value={"upload_status": "uploaded"}) as upload:
                result = publish_daily(root, env)
            self.assertEqual(result["status"], "uploaded")
            self.assertEqual(upload.call_count, 2)
            self.assertIs(upload.call_args.kwargs["environ"], env)



    def test_retry_skips_video_already_uploaded(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "release-readiness.json").write_text(json.dumps({
                "publish_private_ready": True, "publish_public_ready": False,
            }), encoding="utf-8")
            (root / "plan-2026-12-03.json").write_text(json.dumps({"ideas": [{"rank": 1}]}), encoding="utf-8")
            manifest_dir = root / "production"
            manifest_dir.mkdir()
            (manifest_dir / "idea-01-long-manifest.json").write_text(json.dumps({
                "publishing_status": "uploaded",
                "youtube_video_id": "existing123",
                "youtube_url": "https://youtube.com/watch?v=existing123",
            }), encoding="utf-8")
            env = {
                "YOUTUBE_CLIENT_ID": "client",
                "YOUTUBE_CLIENT_SECRET": "secret",
                "YOUTUBE_REFRESH_TOKEN": "refresh",
            }
            with patch("scripts.publish_daily.upload_approved_plan_item", return_value={
                "upload_status": "uploaded", "video_id": "short456",
            }) as upload:
                result = publish_daily(root, env)
            self.assertEqual(upload.call_count, 1)
            self.assertEqual(result["videos"][0]["upload_status"], "already_uploaded")
            self.assertEqual(result["videos"][1]["video_id"], "short456")


    def test_uses_rank_from_plan_instead_of_hardcoded_rank_one(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "release-readiness.json").write_text(json.dumps({
                "publish_private_ready": True, "publish_public_ready": False,
            }), encoding="utf-8")
            (root / "plan-2026-12-03.json").write_text(json.dumps({"ideas": [{"rank": 3}]}), encoding="utf-8")
            manifest_dir = root / "production"
            manifest_dir.mkdir()
            (manifest_dir / "idea-03-long-manifest.json").write_text(json.dumps({
                "publishing_status": "uploaded", "youtube_video_id": "existing789",
            }), encoding="utf-8")
            env = {"YOUTUBE_CLIENT_ID": "client", "YOUTUBE_CLIENT_SECRET": "secret",
                   "YOUTUBE_REFRESH_TOKEN": "refresh"}
            with patch("scripts.publish_daily.upload_approved_plan_item",
                       return_value={"upload_status": "uploaded", "video_id": "short789"}) as upload:
                result = publish_daily(root, env)
            self.assertEqual(result["videos"][0]["upload_status"], "already_uploaded")
            self.assertEqual(upload.call_args.args[1], 3)
            self.assertIn("idea-03-short", str(upload.call_args.args[3]))



if __name__ == "__main__":
    unittest.main()
