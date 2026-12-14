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


    def commons_source(self, file_name):
        return {
            "source_url": f"https://commons.wikimedia.org/wiki/File:{file_name}",
            "media_download_url": "https://upload.wikimedia.org/wikipedia/commons/8/83/Hutong_Meow.webm",
            "platform": "Wikimedia Commons",
            "footage_type": "animation", "creator_ai_label": "not_ai_generated",
            "human_visual_reviewed": True,
            "working_title_vi": "Hoạt hình mèo khám phá Bắc Kinh",
            "content_verified": True, "verification_method": "Xem toàn bộ video và đối chiếu transcript",
            "download_authorized": True, "download_authorization_basis": "CC BY 3.0 license on Commons",
            "license": "CC BY 3.0", "license_url": "https://creativecommons.org/licenses/by/3.0/",
            "creator": "Kaide Wang", "attribution": "Hutong Meow (2014), Kaide Wang, CC BY 3.0.",
            "rights_review": {
                "decision": "approved", "reviewed_by": "BQI human reviewer",
                "reviewed_at": "2026-12-14T09:00:00+09:00",
                "rights_basis": "CC BY 3.0, attribution retained, territory and embedded elements reviewed",
                "likeness_release": "not_applicable", "property_release": "not_applicable",
                "trademark_review": "not_applicable",
            },
            "translation_metadata": {"status": "human_supplied"},
            "segments": [{
                "source_text": f"原文 {index}", "vietnamese_translation": f"Bản dịch {index}",
                "visual_description": f"Mô tả cảnh {index}", "speaker": "Người dẫn",
            } for index in range(6)],
        }

    def test_accepts_two_complete_reviewed_commons_sources(self):
        pair = {
            "long_video_source": self.commons_source("Long.webm"),
            "short_video_source": self.commons_source("Short.webm"),
        }
        self.assertEqual(validate_source_evidence(pair), [])

    def test_rejects_commons_without_human_rights_review(self):
        long_source = self.commons_source("Long.webm")
        short_source = self.commons_source("Short.webm")
        long_source.pop("rights_review")
        pair = {"long_video_source": long_source, "short_video_source": short_source}
        self.assertTrue(any("rights_review" in error for error in validate_source_evidence(pair)))

    def test_rejects_commons_wrong_license_url(self):
        long_source = self.commons_source("Long.webm")
        short_source = self.commons_source("Short.webm")
        long_source["license_url"] = "https://example.com/license"
        pair = {"long_video_source": long_source, "short_video_source": short_source}
        self.assertTrue(any("giấy phép" in error for error in validate_source_evidence(pair)))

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


    def test_rejects_same_github_release_asset_for_both_formats(self):
        pair = self.valid_pair()
        asset = {
            "tag_name": "daily-sources-20261204",
            "asset_name": "same.mp4",
            "sha256": "a" * 64,
        }
        pair["long_video_source"]["github_release_asset"] = dict(asset)
        pair["short_video_source"]["github_release_asset"] = dict(asset)
        self.assertTrue(any("không được trỏ tới cùng" in error
                            for error in validate_source_evidence(pair)))

    def test_rejects_different_asset_names_with_identical_file_hash(self):
        pair = self.valid_pair()
        pair["long_video_source"]["github_release_asset"] = {
            "tag_name": "daily-sources-20261204", "asset_name": "long.mp4", "sha256": "a" * 64
        }
        pair["short_video_source"]["github_release_asset"] = {
            "tag_name": "daily-sources-20261204", "asset_name": "short.mp4", "sha256": "a" * 64
        }
        self.assertTrue(any("cùng nội dung tệp" in error for error in validate_source_evidence(pair)))

    def test_rejects_invalid_github_release_checksum(self):
        pair = self.valid_pair()
        pair["long_video_source"]["github_release_asset"] = {
            "tag_name": "daily-sources-20261204",
            "asset_name": "long.mp4",
            "sha256": "not-a-sha256",
        }
        self.assertTrue(any("SHA-256" in error for error in validate_source_evidence(pair)))

    def test_requires_numeric_source_video_id_for_short_share_urls(self):
        pair = self.valid_pair()
        pair["short_video_source"]["source_url"] = "https://v.douyin.com/AbCdEf/"
        self.assertTrue(any("source_video_id" in error
                            for error in validate_source_evidence(pair)))
        pair["short_video_source"]["source_video_id"] = "1234567890123456789"
        self.assertEqual(validate_source_evidence(pair), [])

    def test_rejects_legacy_single_source_package(self):
        self.assertTrue(any("long_video_source" in error for error in
                            validate_source_evidence(self.source("https://www.douyin.com/video/1234567890"))))


if __name__ == "__main__":
    unittest.main()
