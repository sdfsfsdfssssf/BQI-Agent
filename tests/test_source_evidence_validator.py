import unittest

from scripts.validate_source_evidence import validate_source_evidence


class SourceEvidenceValidatorTests(unittest.TestCase):
    def source(self, url):
        return {
            "source_url": url,
            "platform": "Douyin",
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

    def test_rejects_missing_second_source(self):
        pair = self.valid_pair()
        pair.pop("short_video_source")
        self.assertTrue(any("hai object" in error for error in validate_source_evidence(pair)))

    def test_rejects_same_source_for_both_formats(self):
        pair = self.valid_pair()
        pair["short_video_source"]["source_url"] = pair["long_video_source"]["source_url"]
        self.assertTrue(any("hai source_url" in error for error in validate_source_evidence(pair)))

    def test_rejects_non_douyin_host(self):
        pair = self.valid_pair()
        pair["long_video_source"]["source_url"] = "https://example.com/video/1"
        self.assertTrue(any("Video dài: source_url phải là HTTPS từ Douyin" in error
                            for error in validate_source_evidence(pair)))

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

    def test_rejects_legacy_single_source_package(self):
        self.assertTrue(any("long_video_source" in error for error in
                            validate_source_evidence(self.source("https://www.douyin.com/video/1234567890"))))


if __name__ == "__main__":
    unittest.main()
