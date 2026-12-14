import unittest

from bqi_agent.editorial_approval import (
    attach_editorial_approval, attach_automated_quality_approval,
    scripts_sha256, validate_editorial_approval,
)


class EditorialApprovalTests(unittest.TestCase):
    def scripts(self):
        return {
            "source_evidence": {
                "long_video_source": {"source_url": "https://www.douyin.com/video/1111111111"},
                "short_video_source": {"source_url": "https://www.douyin.com/video/2222222222"},
            },
            "source_metadata": {"translation_metadata": {"status": "human_supplied"}},
            "long_video": {"working_title": "Tiêu đề video dài đã kiểm tra", "sections": [{
                "narration": "Lời thoại đầy đủ", "visual": "Mô tả hình ảnh", "source_text": "原文", "speaker": "Nhân vật A"
            }]},
            "short_video": {"working_title": "Tiêu đề video ngắn đã kiểm tra", "beats": [{
                "dialogue": "Rút gọn", "visual": "Mô tả cảnh", "source_text": "原文", "speaker": "Nhân vật A"
            }]},
        }

    def approval(self, scripts):
        return {
            "decision": "approved", "reviewer": "editor@example.com",
            "approved_at": "2026-12-03T10:00:00+07:00",
            "matched_trend_title": "Tiêu đề xu hướng",
            "script_sha256": scripts_sha256(scripts),
            "approved_formats": ["long", "short"],
        }

    def test_accepts_hash_bound_approval_for_both_formats(self):
        scripts = self.scripts()
        result = attach_editorial_approval(scripts, self.approval(scripts), "Tiêu đề xu hướng")
        self.assertTrue(result["long_video"]["approval"]["passed"])
        self.assertTrue(result["short_video"]["approval"]["passed"])

    def test_rejects_changed_script(self):
        scripts = self.scripts()
        approval = self.approval(scripts)
        scripts["long_video"]["sections"][0]["narration"] = "Đã sửa"
        passed, reason = validate_editorial_approval(scripts, approval, "Tiêu đề xu hướng")
        self.assertFalse(passed)
        self.assertIn("hash", reason)

    def test_rejects_changed_source_evidence(self):
        scripts = self.scripts()
        approval = self.approval(scripts)
        scripts["source_evidence"]["transcript"] = "Nguồn đã bị thay đổi"
        passed, reason = validate_editorial_approval(scripts, approval, "Tiêu đề xu hướng")
        self.assertFalse(passed)
        self.assertIn("hash", reason)

    def test_rejects_missing_format(self):
        scripts = self.scripts()
        approval = self.approval(scripts)
        approval["approved_formats"] = ["long"]
        passed, _ = validate_editorial_approval(scripts, approval, "Tiêu đề xu hướng")
        self.assertFalse(passed)

    def test_rejects_timezone_free_timestamp(self):
        scripts = self.scripts()
        approval = self.approval(scripts)
        approval["approved_at"] = "2026-12-03T10:00:00"
        passed, _ = validate_editorial_approval(scripts, approval, "Tiêu đề xu hướng")
        self.assertFalse(passed)

    def test_automated_gate_accepts_complete_human_supplied_bilingual_scripts(self):
        def source(url):
            return {
                "content_verified": True,
                "human_visual_reviewed": True,
                "verification_method": "Đối chiếu clip gốc và transcript",
                "source_url": url,
                "platform": "Douyin",
                "download_authorized": True,
                "segments": [{
                    "source_text": f"原文 {i}",
                    "vietnamese_translation": f"Bản dịch câu {i}",
                    "visual_description": f"Mô tả cảnh {i}",
                    "speaker": "Nhân vật A",
                } for i in range(1, 7)],
            }
        evidence = {
            "long_video_source": source("https://www.douyin.com/video/1111111111"),
            "short_video_source": source("https://www.douyin.com/video/2222222222"),
        }
        scripts = self.scripts()
        scripts["long_video"]["sections"] = [{
            "narration": f"Lời thoại {i}", "visual": f"Mô tả hình ảnh {i}",
            "source_text": f"原文 {i}", "speaker": "Nhân vật A",
        } for i in range(1, 7)]
        scripts["short_video"]["beats"] = [{
            "dialogue": f"Rút gọn {i}", "visual": f"Mô tả cảnh {i}",
            "source_text": f"原文 {i}", "speaker": "Nhân vật A",
        } for i in range(1, 6)]
        result = attach_automated_quality_approval(scripts, evidence, "Trend")
        self.assertTrue(result["long_video"]["approval"]["passed"])
        self.assertTrue(result["short_video"]["approval"]["passed"])
        self.assertEqual(result["long_video"]["approval"]["approval_method"], "automated_quality_gate")
        self.assertTrue(result["long_video"]["approval"]["script_sha256"])

    def test_automated_gate_blocks_machine_translation_pending_review(self):
        def source(url):
            return {
                "content_verified": True, "human_visual_reviewed": True, "verification_method": "Verified",
                "source_url": url, "platform": "Douyin", "download_authorized": True,
                "segments": [{
                    "source_text": f"原文 {i}", "vietnamese_translation": f"Bản dịch {i}",
                    "visual_description": f"Cảnh {i}", "speaker": "Nhân vật A",
                } for i in range(1, 7)],
            }
        evidence = {
            "long_video_source": source("https://www.douyin.com/video/1111111111"),
            "short_video_source": source("https://www.douyin.com/video/2222222222"),
        }
        scripts = self.scripts()
        scripts["source_metadata"]["translation_metadata"] = {
            "status": "machine_translated_pending_human_review"
        }
        result = attach_automated_quality_approval(scripts, evidence, "Trend")
        self.assertFalse(result["long_video"]["approval"]["passed"])
        self.assertFalse(result["short_video"]["approval"]["passed"])
        self.assertFalse(result["long_video"]["approval"]["checks"]["human_supplied_translation"])



    def test_automated_gate_accepts_commons_only_with_license_attribution_and_rights_review(self):
        def commons_source(url):
            return {
                "content_verified": True, "human_visual_reviewed": True, "verification_method": "Full video reviewed against transcript",
                "source_url": url, "platform": "Wikimedia Commons",
                "media_download_url": f"https://upload.wikimedia.org/wikipedia/commons/8/83/{url.rsplit(':', 1)[-1]}",
                "download_authorized": True, "download_authorization_basis": "CC BY 3.0 license on Commons",
                "license": "CC BY 3.0", "license_url": "https://creativecommons.org/licenses/by/3.0/",
                "creator": "Kaide Wang", "attribution": "Hutong Meow (2014), Kaide Wang, CC BY 3.0.",
                "rights_review": {
                    "decision": "approved", "reviewed_by": "BQI human reviewer",
                    "reviewed_at": "2026-12-14T09:00:00+09:00",
                    "rights_basis": "CC BY 3.0; attribution retained; territory and embedded elements reviewed",
                    "likeness_release": "not_applicable", "property_release": "not_applicable",
                    "trademark_review": "not_applicable",
                },
                "segments": [{
                    "source_text": f"原文 {i}", "vietnamese_translation": f"Bản dịch {i}",
                    "visual_description": f"Cảnh {i}", "speaker": "Người dẫn",
                } for i in range(1, 7)],
            }
        evidence = {
            "long_video_source": commons_source("https://commons.wikimedia.org/wiki/File:Long_Source.webm"),
            "short_video_source": commons_source("https://commons.wikimedia.org/wiki/File:Short_Source.webm"),
        }
        scripts = self.scripts()
        scripts["long_video"]["sections"] = [{
            "narration": f"Lời thoại {i}", "visual": f"Mô tả hình ảnh {i}",
            "source_text": f"原文 {i}", "speaker": "Người dẫn",
        } for i in range(1, 7)]
        scripts["short_video"]["beats"] = [{
            "dialogue": f"Rút gọn {i}", "visual": f"Mô tả cảnh {i}",
            "source_text": f"原文 {i}", "speaker": "Người dẫn",
        } for i in range(1, 6)]
        result = attach_automated_quality_approval(scripts, evidence, "Trend")
        self.assertTrue(result["approval"]["passed"])

    def test_automated_gate_rejects_commons_without_human_rights_review(self):
        source = {
            "content_verified": True, "human_visual_reviewed": True, "verification_method": "Reviewed",
            "source_url": "https://commons.wikimedia.org/wiki/File:Example.webm",
            "media_download_url": "https://upload.wikimedia.org/wikipedia/commons/a/a1/Example.webm",
            "platform": "Wikimedia Commons", "download_authorized": True,
            "download_authorization_basis": "CC BY 3.0 license",
            "license": "CC BY 3.0", "license_url": "https://creativecommons.org/licenses/by/3.0/",
            "creator": "Creator", "attribution": "Creator, CC BY 3.0",
            "segments": [{
                "source_text": f"原文 {i}", "vietnamese_translation": f"Bản dịch {i}",
                "visual_description": f"Cảnh {i}", "speaker": "Người dẫn",
            } for i in range(1, 7)],
        }
        evidence = {"long_video_source": source, "short_video_source": {**source,
            "source_url": "https://commons.wikimedia.org/wiki/File:Another.webm"}}
        scripts = self.scripts()
        result = attach_automated_quality_approval(scripts, evidence, "Trend")
        self.assertFalse(result["approval"]["passed"])
        self.assertFalse(result["approval"]["checks"]["source_content_verified"])

if __name__ == "__main__":
    unittest.main()
