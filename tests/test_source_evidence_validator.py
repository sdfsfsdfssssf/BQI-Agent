import unittest

from scripts.validate_source_evidence import validate_source_evidence


class SourceEvidenceValidatorTests(unittest.TestCase):
    def source(self, url):
        return {
            "source_url": url,
            "platform": "Douyin",
            "footage_type": "live_action",
            "creator_ai_label": "not_ai_generated",
            "human_visual_reviewed": True,
            "working_title_vi": "Câu chuyện đảo chiều bất ngờ",
            "content_verified": True,
            "verification_method": "Đối chiếu video nguồn và transcript",
            "download_authorized": True,
            "download_authorization_basis": "Video do BQI sở hữu",
            "translation_metadata": {"status": "human_supplied"},
            "segments": [{
                "source_text": f"原文 {index}",
                "vietnamese_translation": f"Bản dịch câu {index}",
                "visual_description": f"Mô tả cảnh {index}",
                "speaker": "Nhân vật A",
            } for index in range(6)],
        }

    def valid_pair(self):
        return {
            "matched_trend_title": "Trend title",
            "long_video_source": self.source("https://www.douyin.com/video/1234567890"),
            "short_video_source": self.source("https://www.douyin.com/video/9876543210"),
        }


    def test_accepts_two_complete_independent_douyin_sources(self):
        self.assertEqual(validate_source_evidence(self.valid_pair()), [])

    def test_accepts_complete_owner_supplied_pair_without_trend_metadata(self):
        pair = self.valid_pair()
        pair.pop("matched_trend_title")
        self.assertEqual(validate_source_evidence(pair), [])

    def test_accepts_multiple_independent_source_packages(self):
        first = self.valid_pair()
        second = self.valid_pair()
        second["long_video_source"]["source_url"] = "https://www.douyin.com/video/1111111111"
        second["short_video_source"]["source_url"] = "https://www.douyin.com/video/2222222222"
        self.assertEqual(validate_source_evidence([first, second]), [])

    def test_rejects_empty_source_package_array(self):
        self.assertTrue(validate_source_evidence([]))

    def test_rejects_missing_second_source(self):
        pair = self.valid_pair()
        pair.pop("short_video_source")
        self.assertTrue(any("hai object" in error for error in validate_source_evidence(pair)))

    def test_rejects_same_source_for_both_formats(self):
        pair = self.valid_pair()
        pair["short_video_source"]["source_url"] = pair["long_video_source"]["source_url"]
        self.assertTrue(any("hai source_url" in error for error in validate_source_evidence(pair)))

    def test_rejects_different_urls_with_same_douyin_video_id(self):
        pair = self.valid_pair()
        pair["short_video_source"]["source_url"] = "https://v.douyin.com/another-short-link/"
        pair["short_video_source"]["source_video_id"] = "1234567890"
        pair["long_video_source"]["source_video_id"] = "1234567890"
        self.assertTrue(any("hai source_video_id" in error for error in validate_source_evidence(pair)))

    def test_rejects_same_video_id_extracted_from_distinct_urls(self):
        pair = self.valid_pair()
        pair["long_video_source"]["source_url"] = "https://www.douyin.com/video/1234567890"
        pair["short_video_source"]["source_url"] = "https://douyin.com/video/1234567890?share=1"
        self.assertTrue(any("hai source_video_id" in error for error in validate_source_evidence(pair)))

    def test_rejects_explicit_source_id_that_conflicts_with_url(self):
        pair = self.valid_pair()
        pair["long_video_source"]["source_video_id"] = "1111111111"
        self.assertTrue(any("không khớp ID" in error for error in validate_source_evidence(pair)))

    def test_rejects_malformed_source_url_without_crashing(self):
        pair = self.valid_pair()
        pair["long_video_source"]["source_url"] = "https://[invalid"
        errors = validate_source_evidence(pair)
        self.assertTrue(any("source_url phải là HTTPS từ Douyin" in error for error in errors))

    def test_rejects_external_media_injection(self):
        pair = self.valid_pair()
        pair["long_video_source"]["github_release_asset"] = {
            "tag_name": "release", "asset_name": "long.mp4", "sha256": "a" * 64
        }
        self.assertTrue(any("Không nhận media qua tệp ngoài" in error
                            for error in validate_source_evidence(pair)))

    def test_rejects_commons_as_video_source(self):
        pair = self.valid_pair()
        pair["long_video_source"]["platform"] = "Wikimedia Commons"
        self.assertTrue(any("chỉ được phép là Douyin" in error for error in validate_source_evidence(pair)))

    def test_rejects_non_douyin_host(self):
        pair = self.valid_pair()
        pair["long_video_source"]["source_url"] = "https://example.com/video/1"
        self.assertTrue(any("Video dài: source_url phải là HTTPS từ Douyin" in error
                            for error in validate_source_evidence(pair)))

    def test_accepts_human_reviewed_animation(self):
        pair = self.valid_pair()
        pair["long_video_source"]["footage_type"] = "animation"
        pair["short_video_source"]["footage_type"] = "animation"
        self.assertEqual(validate_source_evidence(pair), [])

    def test_accepts_mixed_live_action_and_animation(self):
        pair = self.valid_pair()
        pair["short_video_source"]["footage_type"] = "animation"
        self.assertEqual(validate_source_evidence(pair), [])

    def test_accepts_ai_generated_animation(self):
        pair = self.valid_pair()
        pair["long_video_source"]["footage_type"] = "ai_generated"
        pair["long_video_source"]["creator_ai_label"] = "ai_generated"
        self.assertEqual(validate_source_evidence(pair), [])

    def test_accepts_unknown_source_and_footage_type(self):
        pair = self.valid_pair()
        pair["short_video_source"]["footage_type"] = "unknown"
        pair["short_video_source"]["creator_ai_label"] = "unknown"
        pair["short_video_source"]["source_origin_status"] = "unknown"
        self.assertEqual(validate_source_evidence(pair), [])

    def test_rejects_unknown_origin_without_retrieval_url(self):
        pair = self.valid_pair()
        pair["short_video_source"]["source_origin_status"] = "unknown"
        pair["short_video_source"]["source_url"] = ""
        errors = validate_source_evidence(pair)
        self.assertTrue(any("source_url phải là HTTPS từ Douyin" in error for error in errors))

    def test_rejects_invalid_origin_status(self):
        pair = self.valid_pair()
        pair["short_video_source"]["source_origin_status"] = "guessed"
        self.assertTrue(any("source_origin_status" in error for error in validate_source_evidence(pair)))

    def test_rejects_machine_translation_pending_review(self):
        pair = self.valid_pair()
        pair["short_video_source"]["translation_metadata"] = {
            "status": "machine_translated_pending_human_review"
        }
        self.assertTrue(any("Bản dịch" in error for error in validate_source_evidence(pair)))

    def test_rejects_missing_scene_evidence(self):
        pair = self.valid_pair()
        pair["long_video_source"]["segments"] = pair["long_video_source"]["segments"][:2]
        self.assertTrue(any("tối thiểu 6" in error for error in validate_source_evidence(pair)))

    def test_rejects_missing_authorization_basis(self):
        pair = self.valid_pair()
        pair["short_video_source"]["download_authorized"] = False
        self.assertTrue(any("download_authorized" in error for error in validate_source_evidence(pair)))


    def test_requires_numeric_source_video_id_for_short_share_urls(self):
        pair = self.valid_pair()
        pair["short_video_source"]["source_url"] = "https://v.douyin.com/AbCdEf/"
        self.assertTrue(any("source_video_id" in error
                            for error in validate_source_evidence(pair)))
        pair["short_video_source"]["source_video_id"] = "1234567890123456789"
        self.assertEqual(validate_source_evidence(pair), [])


    def test_accepts_official_jingxuan_modal_id_without_explicit_id(self):
        pair = self.valid_pair()
        pair["long_video_source"]["source_url"] = "https://jingxuan.douyin.com/jingxuan?modal_id=1234567890"
        pair["long_video_source"].pop("source_video_id", None)
        self.assertEqual(validate_source_evidence(pair), [])

    def test_rejects_explicit_id_that_conflicts_with_modal_id(self):
        pair = self.valid_pair()
        pair["long_video_source"]["source_url"] = "https://jingxuan.douyin.com/jingxuan?modal_id=1234567890"
        pair["long_video_source"]["source_video_id"] = "1111111111"
        self.assertTrue(any("không khớp ID" in error for error in validate_source_evidence(pair)))

    def test_rejects_duplicate_ids_hidden_in_modal_id_urls(self):
        pair = self.valid_pair()
        pair["long_video_source"]["source_url"] = "https://jingxuan.douyin.com/jingxuan?modal_id=1234567890"
        pair["short_video_source"]["source_url"] = "https://www.douyin.com/video/1234567890"
        pair["long_video_source"].pop("source_video_id", None)
        pair["short_video_source"].pop("source_video_id", None)
        self.assertTrue(any("hai source_video_id" in error for error in validate_source_evidence(pair)))

    def test_rejects_legacy_single_source_package(self):
        self.assertTrue(any("long_video_source" in error for error in
                            validate_source_evidence(self.source("https://www.douyin.com/video/1234567890"))))


if __name__ == "__main__":
    unittest.main()
