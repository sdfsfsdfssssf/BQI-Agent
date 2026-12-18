import hashlib
import json
import re
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bqi_agent import pipeline


def source(url, title="Câu chuyện có tình tiết bất ngờ", speaker="Nhân vật A"):
    return {
        "source_url": url,
        "platform": "Douyin",
        "source_video_id": re.search(r"/video/(\d+)", url).group(1),
        "source_sha256": hashlib.sha256(url.encode()).hexdigest(),
        "source_language": "zh-CN",
        "working_title_vi": title,
        "content_verified": True,
        "human_visual_reviewed": True,
        "verification_method": "Đối chiếu video gốc và transcript",
        "download_authorized": True,
        "download_authorization_basis": "Video do BQI sở hữu hoặc có quyền tái sử dụng",
        "translation_metadata": {"status": "human_supplied", "engine": "human"},
        "segments": [{
            "source_text": f"Chinese source line {i}",
            "vietnamese_translation": f"Bản dịch tiếng Việt câu {i}",
            "visual_description": f"Mô tả hình ảnh cảnh {i}",
            "speaker": speaker,
        } for i in range(1, 7)],
    }


def pair(title, long_url, short_url):
    return {
        "matched_trend_title": title,
        "long_video_source": source(long_url),
        "short_video_source": source(short_url),
    }


class PipelineSourceGuardTests(unittest.TestCase):
    def test_malformed_optional_source_secret_degrades_to_research_only(self):
        with patch.dict(os.environ, {
            "BQI_SOURCE_EVIDENCE_JSON": "{not-json",
            "BQI_SOURCE_EVIDENCE_PATH": "/tmp/bqi-source-evidence-does-not-exist.json",
        }, clear=True):
            self.assertIsNone(pipeline._load_external_source_evidence())

    def test_empty_source_secret_degrades_to_research_only(self):
        with patch.dict(os.environ, {
            "BQI_SOURCE_EVIDENCE_JSON": "   ",
            "BQI_SOURCE_EVIDENCE_PATH": "/tmp/bqi-source-evidence-does-not-exist.json",
        }, clear=True):
            self.assertIsNone(pipeline._load_external_source_evidence())

    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_non_douyin_discovery_candidate_is_kept_only_as_research_lead(self, rank_items, collect):
        candidate = {"title": "Trend", "url": "https://news.example/item", "platform": "Google News"}
        collect.return_value = [candidate]
        rank_items.return_value = [{**candidate, "score": 3, "reasons": ["test"], "accepted": True}]
        plan = pipeline.build_plan({
            "channel_name": "BQI", "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
        })
        self.assertEqual(len(plan["ideas"]), 1)
        self.assertFalse(plan["ideas"][0]["source_url_eligible"])
        self.assertEqual(plan["ideas"][0]["production_mode"], "blocked_waiting_for_real_source_media")
        self.assertEqual(plan["source_evidence_count"], 0)

    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_douyin_trend_without_dual_source_evidence_is_blocked(self, rank_items, collect):
        candidate = {"title": "Trend", "url": "https://www.douyin.com/video/1234567890",
                     "platform": "Douyin", "source": "Douyin"}
        collect.return_value = [candidate]
        rank_items.return_value = [{**candidate, "score": 3, "reasons": ["test"], "accepted": True}]
        plan = pipeline.build_plan({
            "channel_name": "BQI", "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
        })
        self.assertEqual(plan["ideas"][0]["production_mode"], "blocked_waiting_for_real_source_media")
        self.assertEqual(plan["ideas"][0]["scripts"], {})

    def test_rejects_same_douyin_url_for_both_formats(self):
        item = {"source_evidence": pair(
            "Trend", "https://www.douyin.com/video/1234567890",
            "https://www.douyin.com/video/1234567890"
        )}
        self.assertFalse(pipeline._source_evidence_ready(item))

    @patch("bqi_agent.pipeline._load_external_source_evidence")
    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_owner_dual_source_pair_passes_automated_quality_gate(self, rank_items, collect, load_evidence):
        title = "中国搞笑短剧：意外反转"
        candidate = {"title": title, "url": "https://www.douyin.com/video/1234567890",
                     "platform": "Douyin", "source": "Douyin"}
        collect.return_value = [candidate]
        rank_items.return_value = [{**candidate, "score": 5, "reasons": ["test"], "accepted": True}]
        load_evidence.return_value = pair(
            title, "https://www.douyin.com/video/1111111111",
            "https://www.douyin.com/video/2222222222"
        )
        plan = pipeline.build_plan({
            "channel_name": "BQI", "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
        })
        scripts = plan["ideas"][0]["scripts"]
        self.assertTrue(plan["ideas"][0]["source_evidence_supplied"])
        self.assertEqual(len(scripts["long_video"]["sections"]), 6)
        self.assertEqual(len(scripts["short_video"]["beats"]), 5)
        self.assertTrue(scripts["approval"]["passed"])
        self.assertEqual(scripts["source_evidence"]["long_video_source"]["source_url"],
                         "https://www.douyin.com/video/1111111111")
        self.assertEqual(scripts["source_evidence"]["short_video_source"]["source_url"],
                         "https://www.douyin.com/video/2222222222")
        self.assertEqual(plan["ideas"][0]["script_sha256"], pipeline.scripts_sha256(scripts))


    def test_downloaded_source_must_match_reviewed_douyin_id_hash_and_actual_file(self):
        evidence = source("https://www.douyin.com/video/1234567890")
        with tempfile.TemporaryDirectory() as temp:
            media = Path(temp) / "source.mp4"
            media.write_bytes(b"verified-source-bytes")
            digest = hashlib.sha256(media.read_bytes()).hexdigest()
            evidence.update({"source_sha256": digest, "source_size_bytes": media.stat().st_size})
            metadata = {
                "platform": "Douyin", "source_url": evidence["source_url"],
                "video_id": evidence["source_video_id"], "sha256": digest,
                "file_size_bytes": media.stat().st_size, "local_path": str(media),
                "production_use_approved": True,
            }
            pipeline._validate_downloaded_source(metadata, evidence)
            with self.assertRaisesRegex(RuntimeError, "source URL"):
                pipeline._validate_downloaded_source({**metadata, "source_url": "https://www.douyin.com/video/9999999999"}, evidence)
            with self.assertRaisesRegex(RuntimeError, "video ID mismatch"):
                pipeline._validate_downloaded_source({**metadata, "video_id": "9999999999"}, evidence)
            with self.assertRaisesRegex(RuntimeError, "approval"):
                pipeline._validate_downloaded_source({**metadata, "production_use_approved": False}, evidence)
            with self.assertRaisesRegex(RuntimeError, "Douyin-only"):
                pipeline._validate_downloaded_source({**metadata, "platform": "Bilibili"}, evidence)
            with self.assertRaisesRegex(RuntimeError, "Actual downloaded MP4 SHA-256"):
                media.write_bytes(b"tampered-source-bytes")
                pipeline._validate_downloaded_source(metadata, evidence)

    def test_downloaded_source_rejects_invalid_hash_missing_file_and_size_mismatch(self):
        evidence = source("https://www.douyin.com/video/1234567890")
        with tempfile.TemporaryDirectory() as temp:
            media = Path(temp) / "source.mp4"
            media.write_bytes(b"verified-source-bytes")
            digest = hashlib.sha256(media.read_bytes()).hexdigest()
            evidence.update({"source_sha256": digest, "source_size_bytes": media.stat().st_size})
            metadata = {
                "platform": "Douyin", "source_url": evidence["source_url"],
                "video_id": evidence["source_video_id"], "sha256": digest,
                "file_size_bytes": media.stat().st_size, "local_path": str(media),
                "production_use_approved": True,
            }
            with self.assertRaisesRegex(RuntimeError, "SHA-256"):
                pipeline._validate_downloaded_source(metadata, {**evidence, "source_sha256": "invalid"})
            with self.assertRaisesRegex(RuntimeError, "size"):
                pipeline._validate_downloaded_source(metadata, {**evidence, "source_size_bytes": 999})
            with self.assertRaisesRegex(RuntimeError, "metadata does not match"):
                pipeline._validate_downloaded_source({**metadata, "file_size_bytes": 999}, evidence)
            media.unlink()
            with self.assertRaisesRegex(RuntimeError, "missing or empty"):
                pipeline._validate_downloaded_source(metadata, evidence)

    def test_source_evidence_can_be_loaded_from_environment_secret(self):
        payload = pair("Trend", "https://www.douyin.com/video/1", "https://www.douyin.com/video/2")
        with patch.dict(os.environ, {"BQI_SOURCE_EVIDENCE_JSON": json.dumps(payload)}):
            self.assertEqual(pipeline._load_external_source_evidence(), [payload])

    @patch("bqi_agent.pipeline._load_external_source_evidence")
    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_evidence_for_different_trend_is_not_attached(self, rank_items, collect, load_evidence):
        candidate = {"title": "Actual discovered title", "url": "https://www.douyin.com/video/1234567890",
                     "platform": "Douyin", "source": "Douyin"}
        collect.return_value = [candidate]
        rank_items.return_value = [{**candidate, "score": 5, "reasons": [], "accepted": True}]
        load_evidence.return_value = pair(
            "A different title", "https://www.douyin.com/video/1", "https://www.douyin.com/video/2"
        )
        plan = pipeline.build_plan({
            "channel_name": "BQI", "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
        })
        self.assertFalse(plan["ideas"][0]["source_evidence_supplied"])
        self.assertEqual(plan["ideas"][0]["scripts"], {})

    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_bilibili_candidate_is_kept_only_as_research_lead(self, rank_items, collect):
        candidate = {"title": "Bilibili candidate", "url": "https://www.bilibili.com/video/BV123",
                     "platform": "Bilibili", "source": "Bilibili"}
        collect.return_value = [candidate]
        rank_items.return_value = [{**candidate, "score": 10, "reasons": [], "accepted": True}]
        plan = pipeline.build_plan({
            "channel_name": "BQI", "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
        })
        self.assertEqual(len(plan["ideas"]), 1)
        self.assertFalse(plan["ideas"][0]["source_url_eligible"])
        self.assertEqual(plan["ideas"][0]["production_mode"], "blocked_waiting_for_real_source_media")
        self.assertEqual(plan["source_evidence_count"], 0)



if __name__ == "__main__":
    unittest.main()
