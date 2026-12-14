import unittest

from scripts.validate_source_evidence import validate_source_evidence


class SourceEvidenceURLSecurityTests(unittest.TestCase):
    def package(self, source_url):
        def source(url):
            return {
                "source_url": url,
                "platform": "Douyin",
                "footage_type": "live_action",
                "creator_ai_label": "not_ai_generated",
                "human_visual_reviewed": True,
                "working_title_vi": "Câu chuyện giải trí bất ngờ",
                "content_verified": True,
                "verification_method": "Đối chiếu video và phụ đề gốc",
                "download_authorized": True,
                "download_authorization_basis": "Video do BQI sở hữu",
                "segments": [
                    {"source_text": f"source {i}", "vietnamese_translation": f"dịch {i}",
                     "visual_description": f"cảnh {i}", "speaker": "Người dẫn"}
                    for i in range(1, 7)
                ],
                "translation_metadata": {"status": "human_reviewed"},
            }
        return {
            "matched_trend_title": "Một câu chuyện giải trí đang thịnh hành",
            "long_video_source": source(source_url),
            "short_video_source": source("https://www.douyin.com/video/9876543210"),
        }

    def test_accepts_supported_https_url(self):
        self.assertEqual(validate_source_evidence(self.package("https://www.douyin.com/video/1234567890")), [])

    def test_rejects_embedded_credentials(self):
        self.assertTrue(validate_source_evidence(self.package("https://user:pass@www.douyin.com/video/1234567890")))

    def test_rejects_custom_port(self):
        self.assertTrue(validate_source_evidence(self.package("https://www.douyin.com:8443/video/1234567890")))

    def test_rejects_fragment(self):
        self.assertTrue(validate_source_evidence(self.package("https://www.douyin.com/video/1234567890#clip")))

    def test_rejects_malformed_url(self):
        self.assertTrue(validate_source_evidence(self.package("https://[broken")))


if __name__ == "__main__":
    unittest.main()
