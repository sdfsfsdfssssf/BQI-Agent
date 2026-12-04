import unittest

from scripts.validate_source_evidence import validate_source_evidence


class SourceEvidenceValidatorTests(unittest.TestCase):
    def valid_package(self):
        return {
            "matched_trend_title": "Trend title",
            "source_url": "https://www.douyin.com/video/1234567890",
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

    def test_accepts_complete_source_package(self):
        self.assertEqual(validate_source_evidence(self.valid_package()), [])

    def test_rejects_host_not_supported_by_downloader(self):
        package = self.valid_package()
        package["source_url"] = "https://example.com/video/1"
        self.assertTrue(any("source_url phải là HTTPS từ Douyin" in error
                            for error in validate_source_evidence(package)))

    def test_rejects_machine_translation_pending_review(self):
        package = self.valid_package()
        package["translation_metadata"] = {"status": "machine_translated_pending_human_review"}
        self.assertTrue(any("Bản dịch" in error for error in validate_source_evidence(package)))

    def test_rejects_missing_scene_evidence(self):
        package = self.valid_package()
        package["segments"] = package["segments"][:2]
        self.assertTrue(any("tối thiểu 6" in error for error in validate_source_evidence(package)))

    def test_accepts_multiple_independent_source_packages(self):
        first = self.valid_package()
        second = self.valid_package()
        second["matched_trend_title"] = "A second verified trend"
        self.assertEqual(validate_source_evidence([first, second]), [])

    def test_reports_invalid_package_index_in_source_array(self):
        first = self.valid_package()
        second = self.valid_package()
        second["download_authorized"] = False
        errors = validate_source_evidence([first, second])
        self.assertTrue(any("Gói nguồn 2" in error and "download_authorized" in error for error in errors))

    def test_rejects_empty_source_array(self):
        self.assertTrue(any("không được rỗng" in error for error in validate_source_evidence([])))

    def test_rejects_duplicate_trend_keys_in_source_registry(self):
        first = self.valid_package()
        second = self.valid_package()
        errors = validate_source_evidence([first, second])
        self.assertTrue(any("matched_trend_title bị trùng" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
