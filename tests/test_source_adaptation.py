import json
import unittest
from unittest.mock import patch

from bqi_agent.source_adaptation import build_source_led_scripts, SourceAdaptationError
from bqi_agent.production import script_to_srt
from bqi_agent.pipeline import build_plan


def evidence():
    return {
        "content_verified": True,
        "verification_method": "Đối chiếu video gốc và transcript từng phân đoạn",
        "source_url": "https://source.example/video/123",
        "platform": "authorized source",
        "working_title_vi": "Câu chuyện bất ngờ phía sau đoạn video",
        "segments": [
            {
                "source_text": f"原文第{i}段",
                "vietnamese_translation": f"Bản dịch tiếng Việt đoạn số {i}.",
                "visual_description": f"Hình ảnh mô tả phân đoạn số {i}.",
                "speaker": "Nhân vật A",
            }
            for i in range(1, 7)
        ],
    }


class SourceAdaptationTests(unittest.TestCase):
    def test_builds_long_and_short_only_from_supplied_translations(self):
        result = build_source_led_scripts(evidence())
        self.assertEqual(len(result["long_video"]["sections"]), 6)
        self.assertEqual(len(result["short_video"]["beats"]), 5)
        self.assertEqual(result["long_video"]["sections"][0]["time"], "00:00–00:30")
        self.assertEqual(result["short_video"]["beats"][0]["time"], "00:00–00:06")
        self.assertIn("00:00:00,000 --> 00:00:30,000", script_to_srt(result["long_video"]))
        self.assertIn("00:00:00,000 --> 00:00:06,000", script_to_srt(result["short_video"]))
        self.assertEqual(
            result["long_video"]["sections"][0]["narration"],
            "Bản dịch tiếng Việt đoạn số 1.",
        )
        self.assertFalse(result["approval"]["passed"])
        self.assertFalse(result["source_metadata"]["requires_human_semantic_review"])


    def test_owner_supplied_pair_runs_without_trend_rediscovery(self):
        def source(video_id, title):
            item = {
                "source_url": f"https://www.douyin.com/video/{video_id}",
                "source_video_id": video_id,
                "source_sha256": __import__("hashlib").sha256(video_id.encode("utf-8")).hexdigest(),
                "platform": "Douyin",
                "source_origin_status": "unknown",
                "footage_type": "ai_generated",
                "creator_ai_label": "ai_generated",
                "human_visual_reviewed": True,
                "source_language": "zh-CN",
                "working_title_vi": title,
                "content_verified": True,
                "verification_method": "Người biên tập xem trực tiếp toàn bộ video và đối chiếu từng đoạn.",
                "download_authorized": True,
                "download_authorization_basis": "Chủ kênh xác nhận quyền sử dụng tệp nguồn này.",
                "translation_metadata": {"status": "human_supplied", "engine": "human"},
                "segments": [
                    {
                        "source_text": f"原文第{i}段",
                        "vietnamese_translation": f"Bản dịch tiếng Việt đoạn số {i}.",
                        "visual_description": f"Cảnh hình ảnh số {i}.",
                        "speaker": "Người dẫn",
                    }
                    for i in range(1, 7)
                ],
            }
            return item

        package = {
            "schema_version": 2,
            "long_video_source": source("7703599524312386866", "Câu chuyện tập một từ video nguồn"),
            "short_video_source": source("7704327841667730729", "Câu chuyện tập hai từ video nguồn"),
        }
        config = {
            "channel_name": "BQI.P11",
            "channel_handle": "@BQI.P11",
            "daily_targets": {"long_video": 1, "short_video": 1},
            "publishing": {"enabled": False},
        }
        with patch.dict("os.environ", {"BQI_SOURCE_EVIDENCE_JSON": json.dumps(package)}, clear=False):
            with patch("bqi_agent.pipeline.collect", return_value=[]), patch(
                "bqi_agent.pipeline.rank_items", return_value=[]
            ):
                plan = build_plan(config)
        self.assertEqual(len(plan["ideas"]), 1)
        idea = plan["ideas"][0]
        self.assertEqual(idea["discovery_type"], "owner_supplied_source")
        self.assertTrue(idea["source_evidence_supplied"])
        self.assertEqual(idea["source_url"], package["long_video_source"]["source_url"])
        self.assertTrue(idea["scripts"]["long_video"]["sections"])
        self.assertTrue(idea["scripts"]["short_video"]["beats"])

    def test_requires_source_content_verification(self):
        item = evidence()
        item["content_verified"] = False
        with self.assertRaises(SourceAdaptationError):
            build_source_led_scripts(item)

    def test_requires_verification_method(self):
        item = evidence()
        item["verification_method"] = ""
        with self.assertRaises(SourceAdaptationError):
            build_source_led_scripts(item)

    def test_does_not_require_copyright_confirmation_fields(self):
        item = evidence()
        self.assertNotIn("rights_status", item)
        self.assertNotIn("rights_basis", item)
        result = build_source_led_scripts(item)
        self.assertEqual(result["source_metadata"]["copyright_confirmation"], "disabled_by_owner_configuration")

    def test_rejects_missing_translation_or_visual(self):
        item = evidence()
        item["segments"][0]["vietnamese_translation"] = ""
        with self.assertRaises(SourceAdaptationError):
            build_source_led_scripts(item)

    def test_rejects_insufficient_segments(self):
        item = evidence()
        item["segments"] = item["segments"][:4]
        with self.assertRaises(SourceAdaptationError):
            build_source_led_scripts(item)

    def test_preserves_source_timestamps_and_audio_speaker_labels(self):
        item = evidence()
        for index, segment in enumerate(item["segments"]):
            segment["start_seconds"] = float(index * 3)
            segment["end_seconds"] = float(index * 3 + 2)
            segment["speaker"] = "SPEAKER_00" if index % 2 == 0 else "SPEAKER_01"
        result = build_source_led_scripts(item)
        first_long = result["long_video"]["sections"][0]
        second_short = result["short_video"]["beats"][1]
        self.assertEqual(first_long["start_seconds"], 0.0)
        self.assertEqual(first_long["end_seconds"], 2.0)
        self.assertEqual(first_long["speaker"], "SPEAKER_00")
        self.assertEqual(second_short["start_seconds"], 3.0)
        self.assertEqual(second_short["speaker"], "SPEAKER_01")

    def test_rejects_incomplete_source_timestamp_pair(self):
        item = evidence()
        item["segments"][0]["start_seconds"] = 1.0
        with self.assertRaisesRegex(SourceAdaptationError, "both start and end"):
            build_source_led_scripts(item)


if __name__ == "__main__":
    unittest.main()
