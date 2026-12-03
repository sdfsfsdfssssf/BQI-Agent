import unittest

from bqi_agent.source_adaptation import build_source_led_scripts, SourceAdaptationError
from bqi_agent.production import script_to_srt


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


if __name__ == "__main__":
    unittest.main()
