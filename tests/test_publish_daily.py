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

    def test_can_publish_only_long_or_short_per_run(self):
        for fmt in ("long", "short"):
            with self.subTest(fmt=fmt), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self._ready(root)
                self._approved_plan(root)
                env = self._env()
                env["BQI_PUBLISH_FORMAT"] = fmt
                with patch("scripts.publish_daily.upload_approved_plan_item",
                           return_value={"upload_status": "uploaded", "video_id": fmt + "123"}) as upload:
                    result = publish_daily(root, env)
                self.assertEqual(result["status"], "uploaded")
                self.assertEqual(upload.call_count, 1)
                self.assertEqual(upload.call_args.args[2], fmt)
                self.assertEqual(result["videos"][0]["format"], fmt)

    def test_rejects_invalid_publish_format_before_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._ready(root)
            self._approved_plan(root)
            env = self._env()
            env["BQI_PUBLISH_FORMAT"] = "reel"
            with patch("scripts.publish_daily.upload_approved_plan_item") as upload:
                result = publish_daily(root, env)
            self.assertEqual(result["status"], "blocked")
            upload.assert_not_called()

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


    def test_ledger_records_distinct_long_and_short_source_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._ready(root)
            plan = self._approved_plan(root)
            data = json.loads(plan.read_text(encoding="utf-8"))
            data["ideas"][0]["scripts"]["source_evidence"] = {
                "long_video_source": {"source_url": "https://www.douyin.com/video/1111111111111111111"},
                "short_video_source": {"source_url": "https://www.douyin.com/video/2222222222222222222"},
            }
            digest = scripts_sha256(data["ideas"][0]["scripts"])
            for format_key in ("long_video", "short_video"):
                data["ideas"][0]["scripts"][format_key]["approval"]["script_sha256"] = digest
            plan.write_text(json.dumps(data), encoding="utf-8")
            manifest_dir = root / "production"
            manifest_dir.mkdir()
            for fmt, video_id in (("long", "1111111111111111111"), ("short", "2222222222222222222")):
                (manifest_dir / f"idea-01-{fmt}-manifest.json").write_text(json.dumps({
                    "source_video_metadata": {
                        "platform": "Douyin",
                        "video_id": video_id,
                        "source_url": f"https://www.douyin.com/video/{video_id}",
                    }
                }), encoding="utf-8")
            env = self._env()
            ledger_path = root / "upload-ledger.json"
            env["BQI_UPLOAD_LEDGER_PATH"] = str(ledger_path)
            with patch("scripts.publish_daily.upload_approved_plan_item", side_effect=[
                {"upload_status": "uploaded", "video_id": "long123"},
                {"upload_status": "uploaded", "video_id": "short123"},
            ]):
                result = publish_daily(root, env)
            self.assertEqual(result["status"], "uploaded")
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            by_format = {entry["format"]: entry["source_url"] for entry in ledger["entries"]}
            self.assertEqual(by_format["long"], "https://www.douyin.com/video/1111111111111111111")
            self.assertEqual(by_format["short"], "https://www.douyin.com/video/2222222222222222222")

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
