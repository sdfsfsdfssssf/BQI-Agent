from __future__ import annotations

import unittest

from bqi_agent.source_review import build_source_review_draft


class SourceReviewDraftTests(unittest.TestCase):
    def _subtitle_check(self, count=6):
        return {
            "status": "public_subtitles_retrieved",
            "tracks": [{
                "language": "zh-CN",
                "cues": [
                    {"start": i * 2, "end": i * 2 + 1.5, "text": f"中文原文第{i + 1}段"}
                    for i in range(count)
                ],
            }],
        }

    def test_builds_unverified_human_review_draft_from_public_captions(self):
        draft = build_source_review_draft(
            trend_title="A discovered China trend",
            source_url="https://www.douyin.com/video/1234567890",
            subtitle_check=self._subtitle_check(),
        )
        self.assertIsNotNone(draft)
        self.assertTrue(draft["draft_only"])
        self.assertIs(draft["content_verified"], False)
        self.assertIs(draft["rights_verified"], False)
        self.assertEqual(len(draft["segments"]), 6)
        self.assertEqual(draft["segments"][0]["source_text"], "中文原文第1段")
        self.assertEqual(draft["segments"][0]["vietnamese_translation"], "")
        self.assertEqual(draft["segments"][0]["visual_description"], "")
        self.assertEqual(draft["segments"][0]["speaker"], "")

    def test_rejects_fewer_than_six_usable_caption_cues(self):
        draft = build_source_review_draft(
            trend_title="A discovered China trend",
            source_url="https://www.douyin.com/video/1234567890",
            subtitle_check=self._subtitle_check(5),
        )
        self.assertIsNone(draft)

    def test_rejects_unverified_or_non_douyin_sources(self):
        self.assertIsNone(build_source_review_draft(
            trend_title="A discovered China trend",
            source_url="http://www.bilibili.com/video/BV1234567890",
            subtitle_check=self._subtitle_check(),
        ))
        self.assertIsNone(build_source_review_draft(
            trend_title="A discovered China trend",
            source_url="https://www.bilibili.com/video/BV1234567890",
            subtitle_check=self._subtitle_check(),
        ))
        invalid = self._subtitle_check()
        invalid["status"] = "no_public_subtitles"
        self.assertIsNone(build_source_review_draft(
            trend_title="A discovered China trend",
            source_url="https://www.douyin.com/video/1234567890",
            subtitle_check=invalid,
        ))


if __name__ == "__main__":
    unittest.main()
