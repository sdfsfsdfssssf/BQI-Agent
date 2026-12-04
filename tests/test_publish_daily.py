from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.publish_daily import publish_daily
from bqi_agent.editorial_approval import scripts_sha256


class PublishDailyTests(unittest.TestCase):
    def _approved_plan(self, root: Path, *, rank: int = 1, add_unapproved_first: bool = False):
        scripts = {
            "long_video": {"status": "approved"},
            "short_video": {"status": "approved"},
        }
        digest = scripts_sha256(scripts)
        for key in ("long_video", "short_video"):
            scripts[key]["approval"] = {
                "approval_method": "hash_bound_human_editorial_review",
                "passed": True,
                "reviewer": "BQI reviewer",
                "approved_at": "2026-12-03T10:00:00+07:00",
                "script_sha256": digest,
                "checks": {"source_verified": True, "script_reviewed": True},
            }
        candidate = {
            "rank": rank,
            "source_url": "https://www.douyin.com/video/source-123",
            "source_content_verified": True,
            "production_mode": "source_led_verified",
            "scripts": scripts,
        }
        ideas = ([{"rank": 1, "source_content_verified": False, "production_mode": "blocked"}]
                 if add_unapproved_first else [])
        ideas.append(candidate)
        plan = root / "plan-2026-12-03.json"
        plan.write_text(json.dumps({"ideas": ideas}), encoding="utf-8")
        return plan

    def _ready(self, root: Path, *, public: bool = False):
        (root / "release-readiness.json").write_text(json.dumps({
            "publish_private_ready": True,
            "publish_public_ready": public,
        }), encoding="utf-8")

    def _env(self):
        return {
            "YOUTUBE_CLIENT_ID": "client",
            "YOUTUBE_CLIENT_SECRET": "secret",
            "YOUTUBE_REFRESH_TOKEN": "refresh",
        }

    def test_blocked_release_is_skipped_without_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "release-readiness.json").write_text(json.dumps({"publish_private_ready": False}))
            result = publish_daily(root, {})
            self.assertEqual(result["status"], "skipped")

    def test_passes_explicit_environment_to_uploader(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._ready(root)
            self._approved_plan(root)
            env = self._env()
            with patch("scripts.publish_daily.upload_approved_plan_item", return_value={"upload_status": "uploaded", "video_id": "mock123"}) as upload:
                result = publish_daily(root, env)
            self.assertEqual(result["status"], "uploaded")
            self.assertEqual(upload.call_count, 2)
            self.assertIs(upload.call_args.kwargs["environ"], env)

    def test_retry_skips_video_already_uploaded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._ready(root)
            self._approved_plan(root)
            manifest_dir = root / "production"
            manifest_dir.mkdir()
            (manifest_dir / "idea-01-long-manifest.json").write_text(json.dumps({
                "publishing_status": "uploaded",
                "youtube_video_id": "existing123",
                "youtube_url": "https://youtube.com/watch?v=existing123",
            }), encoding="utf-8")
            with patch("scripts.publish_daily.upload_approved_plan_item", return_value={
                "upload_status": "uploaded", "video_id": "short456",
            }) as upload:
                result = publish_daily(root, self._env())
            self.assertEqual(upload.call_count, 1)
            self.assertEqual(result["videos"][0]["upload_status"], "already_uploaded")
            self.assertEqual(result["videos"][1]["video_id"], "short456")

    def test_uses_selected_approved_rank_not_first_discovered_idea(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._ready(root)
            self._approved_plan(root, rank=3, add_unapproved_first=True)
            manifest_dir = root / "production"
            manifest_dir.mkdir()
            (manifest_dir / "idea-03-long-manifest.json").write_text(json.dumps({
                "publishing_status": "uploaded", "youtube_video_id": "existing789",
            }), encoding="utf-8")
            with patch("scripts.publish_daily.upload_approved_plan_item",
                       return_value={"upload_status": "uploaded", "video_id": "short789"}) as upload:
                result = publish_daily(root, self._env())
            self.assertEqual(result["videos"][0]["upload_status"], "already_uploaded")
            self.assertEqual(upload.call_args.args[1], 3)
            self.assertIn("idea-03-short", str(upload.call_args.args[3]))

    def test_persistent_ledger_prevents_duplicate_across_invocations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._ready(root)
            self._approved_plan(root)
            env = self._env()
            ledger_path = root / "shared" / "upload-ledger.json"
            env["BQI_UPLOAD_LEDGER_PATH"] = str(ledger_path)
            with patch("scripts.publish_daily.upload_approved_plan_item", side_effect=[
                {"upload_status": "uploaded", "video_id": "long123", "url": "https://youtube.com/watch?v=long123"},
                {"upload_status": "uploaded", "video_id": "short123", "url": "https://youtube.com/watch?v=short123"},
            ]) as upload:
                first = publish_daily(root, env)
                second = publish_daily(root, env)
            self.assertEqual(first["status"], "uploaded")
            self.assertEqual(second["status"], "uploaded")
            self.assertEqual(upload.call_count, 2)
            self.assertEqual([item["upload_status"] for item in second["videos"]],
                             ["already_uploaded", "already_uploaded"])
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            self.assertEqual(len(ledger["entries"]), 2)
            self.assertTrue(all(
                entry.get("source_url") == "https://www.douyin.com/video/source-123"
                for entry in ledger["entries"]
            ))

    def test_uncertain_upload_is_persisted_and_blocks_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._ready(root)
            self._approved_plan(root)
            env = self._env()
            env["BQI_UPLOAD_LEDGER_PATH"] = str(root / "upload-ledger.json")
            with patch("scripts.publish_daily.upload_approved_plan_item", side_effect=RuntimeError("network timeout")) as upload:
                first = publish_daily(root, env)
                second = publish_daily(root, env)
            self.assertEqual(first["status"], "blocked")
            self.assertEqual(second["status"], "blocked")
            self.assertEqual(upload.call_count, 1)
            self.assertEqual(second["videos"][0]["upload_status"], "reconciliation_required")

    def test_blocks_when_no_hash_approved_source_candidate_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._ready(root)
            (root / "plan-2026-12-03.json").write_text(json.dumps({
                "ideas": [{"rank": 1, "source_content_verified": False, "production_mode": "blocked"}]
            }), encoding="utf-8")
            with patch("scripts.publish_daily.upload_approved_plan_item") as upload:
                result = publish_daily(root, self._env())
            self.assertEqual(result["status"], "blocked")
            upload.assert_not_called()


if __name__ == "__main__":
    unittest.main()
