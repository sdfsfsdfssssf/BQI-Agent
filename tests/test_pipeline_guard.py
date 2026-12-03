import unittest
import os
from unittest.mock import patch

from bqi_agent import pipeline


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
    def test_rss_only_candidate_is_blocked_without_source_media(self, rank_items, collect):
        collect.return_value = [{
            "title": "中国搞笑短视频热门",
            "url": "https://news.example/item",
            "source": "Example",
            "language": "zh-CN",
            "region": "CN",
            "discovery_type": "news_rss_metadata",
        }]
        rank_items.return_value = [{
            **collect.return_value[0],
            "score": 3,
            "reasons": ["test"],
            "accepted": True,
        }]
        config = {
            "channel_name": "BQI",
            "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
            "publishing": {"enabled": True},
        }
        plan = pipeline.build_plan(config)
        self.assertEqual(len(plan["ideas"]), 1)
        self.assertFalse(plan["ideas"][0]["source_evidence_supplied"])
        self.assertEqual(plan["ideas"][0]["production_mode"], "blocked_waiting_for_real_source_media")
        self.assertEqual(plan["ideas"][0]["scripts"], {})
        self.assertFalse(plan["ideas"][0]["quality_control"]["approved_for_production"])
        self.assertEqual(plan["source_evidence_count"], 0)

    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_rss_metadata_without_segments_is_blocked(self, rank_items, collect):
        collect.return_value = [{"title": "Trend", "url": "https://news.example/item"}]
        rank_items.return_value = [{
            **collect.return_value[0], "score": 2, "reasons": [], "accepted": True,
            "source_evidence": {
                "source_url": "https://news.example/item",
                "platform": "Google News",
                "summary": "A" * 200,
            },
        }]
        config = {
            "channel_name": "BQI",
            "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
        }
        plan = pipeline.build_plan(config)
        self.assertEqual(plan["source_evidence_count"], 0)
        self.assertEqual(plan["ideas"][0]["production_mode"], "blocked_waiting_for_real_source_media")
        self.assertEqual(plan["ideas"][0]["scripts"], {})

    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_transcript_flag_without_segments_does_not_create_a_source_package(self, rank_items, collect):
        collect.return_value = [{"title": "Chinese short drama plot", "url": "https://news.example/item"}]
        rank_items.return_value = [{
            **collect.return_value[0], "score": 5, "reasons": ["test"], "accepted": True,
            "source_evidence": {
                "source_url": "https://video.example/source",
                "platform": "authorized source",
                "transcript": "A verified transcript with enough words to pass the minimum content length. " * 3,
                            },
        }]
        config = {
            "channel_name": "BQI", "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
        }
        plan = pipeline.build_plan(config)
        self.assertFalse(plan["ideas"][0]["source_evidence_supplied"])
        self.assertEqual(plan["ideas"][0]["production_mode"], "blocked_waiting_for_real_source_media")
        self.assertEqual(plan["ideas"][0]["scripts"], {})
        self.assertFalse(plan["source_led_script_engine_ready"])

    @patch("bqi_agent.pipeline._load_external_source_evidence")
    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_owner_source_package_passes_automated_gate_when_human_translation_is_complete(self, rank_items, collect, load_evidence):
        title = "中国搞笑短剧：意外反转"
        collect.return_value = [{"title": title, "url": "https://news.example/item"}]
        rank_items.return_value = [{
            **collect.return_value[0], "score": 5, "reasons": ["test"], "accepted": True,
        }]
        load_evidence.return_value = {
            "matched_trend_title": title,
            "source_url": "https://authorized.example/video/123",
            "platform": "Douyin",
            "content_verified": True,
            "verification_method": "Đối chiếu video gốc và transcript",
            "download_authorized": True,
            "download_authorization_basis": "Video do BQI sở hữu",
            "summary": "Verified source summary. " * 8,
            "working_title_vi": "Cú đảo chiều không ai ngờ tới",
            "segments": [{
                "source_text": f"Chinese source line {i}",
                "vietnamese_translation": f"Bản dịch tiếng Việt câu {i}",
                "visual_description": f"Mô tả hình ảnh cảnh {i}",
                "speaker": "Nhân vật A",
            } for i in range(1, 7)],
        }
        config = {
            "channel_name": "BQI", "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
        }
        plan = pipeline.build_plan(config)
        scripts = plan["ideas"][0]["scripts"]
        self.assertEqual(plan["ideas"][0]["script_sha256"], pipeline.scripts_sha256(scripts))
        self.assertEqual(len(plan["ideas"][0]["script_sha256"]), 64)
        self.assertTrue(plan["ideas"][0]["source_evidence_supplied"])
        self.assertEqual(len(scripts["long_video"]["sections"]), 6)
        self.assertEqual(len(scripts["short_video"]["beats"]), 5)
        self.assertTrue(scripts["approval"]["passed"])
        self.assertEqual(scripts["approval"]["approval_method"], "automated_quality_gate")
        self.assertTrue(plan["source_led_script_engine_ready"])
        self.assertTrue(plan["ideas"][0]["quality_control"]["passed_structure"])
        self.assertEqual(
            plan["ideas"][0]["quality_control"]["status"],
            "automated_quality_gate_passed_waiting_assets_and_technical_qc",
        )
        self.assertTrue(plan["ideas"][0]["quality_control"]["approved_for_production"])
        self.assertFalse(plan["ideas"][0]["quality_control"]["approved_for_publishing"])

    @patch("bqi_agent.pipeline.translate_source_evidence")
    @patch("bqi_agent.pipeline._load_external_source_evidence")
    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_missing_vietnamese_segments_are_translated_before_script_build(
        self, rank_items, collect, load_evidence, translate
    ):
        title = "中国搞笑短剧：自动翻译测试"
        collect.return_value = [{"title": title, "url": "https://news.example/item"}]
        rank_items.return_value = [{**collect.return_value[0], "score": 5, "reasons": [], "accepted": True}]
        evidence = {
            "matched_trend_title": title,
            "source_url": "https://authorized.example/video/123",
            "platform": "Douyin",
            "content_verified": True,
            "verification_method": "Đối chiếu video gốc và transcript",
            "download_authorized": True,
            "download_authorization_basis": "Permission from source owner",
            "summary": "Verified source summary. " * 8,
            "working_title_vi": "Câu chuyện có cú đảo chiều bất ngờ",
            "segments": [{
                "source_text": f"中文原文第{i}句",
                "visual_description": f"Mô tả cảnh {i}",
                "speaker": "Nhân vật A",
            } for i in range(1, 7)],
        }
        load_evidence.return_value = evidence
        translated = {**evidence, "segments": [
            {**s, "vietnamese_translation": f"Bản dịch câu {i}"}
            for i, s in enumerate(evidence["segments"], start=1)
        ], "translation_metadata": {
            "status": "machine_translated_pending_human_review",
            "engine": "Argos Translate local zh→vi",
            "translated_segments": 6,
        }}
        translate.return_value = translated
        config = {
            "channel_name": "BQI", "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
        }
        plan = pipeline.build_plan(config)
        translate.assert_called_once()
        scripts = plan["ideas"][0]["scripts"]
        self.assertEqual(scripts["long_video"]["sections"][0]["narration"], "Bản dịch câu 1")
        self.assertEqual(
            scripts["source_metadata"]["adaptation_method"],
            "local_machine_translation_then_human_review",
        )
        self.assertFalse(scripts["approval"]["passed"])

    @patch("bqi_agent.pipeline._load_external_source_evidence")
    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_source_package_for_different_trend_is_not_attached(self, rank_items, collect, load_evidence):
        collect.return_value = [{"title": "Actual discovered title", "url": "https://news.example/item"}]
        rank_items.return_value = [{
            **collect.return_value[0], "score": 5, "reasons": [], "accepted": True,
        }]
        load_evidence.return_value = {
            "matched_trend_title": "A different title",
            "source_url": "https://authorized.example/video/123",
            "platform": "Douyin",
            "content_verified": True,
            "verification_method": "Đối chiếu video gốc và transcript",
            "summary": "Verified summary " * 20,
            "working_title_vi": "Tiêu đề video đã được kiểm tra",
            "segments": [],
        }
        config = {
            "channel_name": "BQI", "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
        }
        plan = pipeline.build_plan(config)
        self.assertFalse(plan["ideas"][0]["source_evidence_supplied"])
        self.assertEqual(plan["ideas"][0]["production_mode"], "blocked_waiting_for_real_source_media")
        self.assertEqual(plan["ideas"][0]["scripts"], {})

    def test_source_evidence_can_be_loaded_from_encrypted_environment_secret(self):
        import json
        import os
        from unittest.mock import patch
        payload = {"matched_trend_title": "A supplied title", "content_verified": True}
        with patch.dict(os.environ, {"BQI_SOURCE_EVIDENCE_JSON": json.dumps(payload)}):
            self.assertEqual(pipeline._load_external_source_evidence(), [payload])

    def test_invalid_source_evidence_secret_degrades_to_research_only(self):
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, {
            "BQI_SOURCE_EVIDENCE_JSON": "{not-json",
            "BQI_SOURCE_EVIDENCE_PATH": "/tmp/bqi-source-evidence-not-present.json",
        }):
            self.assertIsNone(pipeline._load_external_source_evidence())

    def test_multiple_source_evidence_packages_are_loaded_without_merging(self):
        import json
        import os
        from unittest.mock import patch
        packages = [
            {"matched_trend_title": "Trend one", "source_url": "https://www.douyin.com/video/1"},
            {"matched_trend_title": "Trend two", "source_url": "https://www.bilibili.com/video/BV1"},
        ]
        with patch.dict(os.environ, {"BQI_SOURCE_EVIDENCE_JSON": json.dumps(packages)}):
            self.assertEqual(pipeline._load_external_source_evidence(), packages)

    @patch("bqi_agent.pipeline._load_editorial_approval", return_value=None)
    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_multi_source_registry_attaches_only_matching_package(self, rank_items, collect, _approval):
        title_one = "中国搞笑短剧：第一个主题"
        title_two = "中国搞笑短剧：第二个主题"
        discovered = [
            {"title": title_one, "url": "https://news.example/1"},
            {"title": title_two, "url": "https://news.example/2"},
        ]
        collect.return_value = discovered
        rank_items.return_value = [
            {**item, "score": 5, "reasons": ["test"], "accepted": True}
            for item in discovered
        ]
        def package(title, url, speaker):
            return {
                "matched_trend_title": title,
                "source_url": url,
                "platform": "Douyin",
                "content_verified": True,
                "verification_method": "Owner checked source video and transcript",
                "download_authorized": True,
                "download_authorization_basis": "Written permission from source owner",
                "working_title_vi": "Câu chuyện có tình tiết bất ngờ",
                "segments": [{
                    "source_text": f"Source line {i}",
                    "vietnamese_translation": f"Bản dịch câu {i}",
                    "visual_description": f"Mô tả cảnh {i}",
                    "speaker": speaker,
                } for i in range(1, 7)],
                "translation_metadata": {"status": "human_supplied", "engine": "human"},
            }
        with patch.object(pipeline, "_load_external_source_evidence", return_value=[
            package(title_one, "https://www.douyin.com/video/1", "Character A"),
            package(title_two, "https://www.bilibili.com/video/BV1", "Character B"),
        ]):
            plan = pipeline.build_plan({
                "channel_name": "BQI", "channel_handle": "@bqi",
                "daily_targets": {"long_video": 1, "short_video": 1},
            })
        self.assertEqual(len(plan["ideas"]), 2)
        self.assertEqual(plan["source_evidence_count"], 2)
        self.assertEqual(
            [idea["scripts"]["source_metadata"]["source_url"] for idea in plan["ideas"]],
            ["https://www.douyin.com/video/1", "https://www.bilibili.com/video/BV1"],
        )


    @patch("bqi_agent.pipeline.prepare_production_package")
    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_dry_run_writes_research_plan_without_production_side_effects(self, rank_items, collect, prepare):
        import tempfile
        from pathlib import Path
        collect.return_value = [{"title": "Verified topic candidate", "url": "https://example.test/topic"}]
        rank_items.return_value = [{
            **collect.return_value[0], "score": 1, "reasons": [], "accepted": True,
        }]
        config = {
            "channel_name": "BQI", "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
            "publishing": {"enabled": False},
        }
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(pipeline, "ROOT", Path(folder)):
                plan, json_path, md_path = pipeline.run_pipeline(config, dry_run=True)
                self.assertTrue(json_path.is_file())
                self.assertTrue(md_path.is_file())
                self.assertEqual(plan["collected_count"], 1)
                self.assertFalse((Path(folder) / "output" / "production").exists())
                prepare.assert_not_called()



    @patch("bqi_agent.pipeline.fetch_bilibili_public_subtitles")
    @patch("bqi_agent.pipeline._load_external_source_evidence", return_value=None)
    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_bilibili_public_subtitle_checks_are_called_for_at_most_three_leads(
        self, rank_items, collect, _evidence, fetch_subtitles
    ):
        items = [{
            "title": f"Bilibili candidate {i}",
            "url": f"https://www.bilibili.com/video/BV1rJQoB4Ev{i}",
            "platform": "Bilibili",
            "source": "Bilibili",
            "language": "zh-CN",
            "region": "CN",
            "discovery_type": "platform_search_metadata",
            "score": 10 - i,
            "reasons": ["test"],
            "accepted": True,
        } for i in range(1, 5)]
        collect.return_value = items
        rank_items.return_value = items
        fetch_subtitles.return_value = {
            "status": "no_public_subtitles",
                        "rights_verified": False,
        }
        config = {
            "channel_name": "BQI",
            "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
        }
        plan = pipeline.build_plan(config)
        self.assertEqual(fetch_subtitles.call_count, 3)
        self.assertEqual(len(plan["ideas"]), 4)
        self.assertEqual(
            [idea["public_subtitle_check"].get("status") for idea in plan["ideas"]],
            ["no_public_subtitles"] * 3 + ["not_checked_limit_reached"],
        )
        self.assertEqual(plan["source_evidence_count"], 0)


    @patch("bqi_agent.pipeline.fetch_bilibili_public_subtitles")
    @patch("bqi_agent.pipeline._load_external_source_evidence", return_value=None)
    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_bilibili_provider_block_stops_followup_subtitle_requests(
        self, rank_items, collect, _evidence, fetch_subtitles
    ):
        items = [{
            "title": f"Bilibili candidate {i}",
            "url": f"https://www.bilibili.com/video/BV1rJQoB4Ev{i}",
            "platform": "Bilibili",
            "source": "Bilibili",
            "language": "zh-CN",
            "region": "CN",
            "discovery_type": "platform_search_metadata",
            "score": 10 - i,
            "reasons": ["test"],
            "accepted": True,
        } for i in range(1, 5)]
        collect.return_value = items
        rank_items.return_value = items
        fetch_subtitles.return_value = {
            "status": "endpoint_blocked_http_412",
                        "rights_verified": False,
        }
        config = {
            "channel_name": "BQI",
            "channel_handle": "@bqi",
            "daily_targets": {"long_video": 1, "short_video": 1},
        }
        plan = pipeline.build_plan(config)
        self.assertEqual(fetch_subtitles.call_count, 1)
        statuses = [idea["public_subtitle_check"]["status"] for idea in plan["ideas"]]
        self.assertEqual(statuses, ["endpoint_blocked_http_412"] + ["skipped_after_provider_block"] * 3)


    @patch("bqi_agent.pipeline._load_editorial_approval", return_value=None)
    @patch("bqi_agent.pipeline._load_external_source_evidence")
    @patch("bqi_agent.pipeline.collect")
    @patch("bqi_agent.pipeline.rank_items")
    def test_human_supplied_source_package_uses_explicit_automated_quality_gate(
        self, rank_items, collect, load_evidence, _approval
    ):
        import os
        from unittest.mock import patch
        title = "中国搞笑短剧：人工翻译内容"
        collect.return_value = [{"title": title, "url": "https://news.example/item"}]
        rank_items.return_value = [{**collect.return_value[0], "score": 5, "reasons": [], "accepted": True}]
        load_evidence.return_value = {
            "matched_trend_title": title,
            "source_url": "https://authorized.example/video/123",
            "platform": "Douyin",
            "content_verified": True,
            "verification_method": "Đối chiếu clip gốc và transcript",
            "download_authorized": True,
            "download_authorization_basis": "Permission from source owner",
            "working_title_vi": "Cú đảo chiều không ai ngờ tới",
            "segments": [{
                "source_text": f"原文第{i}句",
                "vietnamese_translation": f"Bản dịch đã được người cung cấp câu {i}",
                "visual_description": f"Mô tả hình ảnh cảnh {i}",
                "speaker": "Nhân vật A",
            } for i in range(1, 7)],
            "translation_metadata": {"status": "human_supplied", "engine": "human"},
        }
        config = {"channel_name": "BQI", "channel_handle": "@bqi",
                  "daily_targets": {"long_video": 1, "short_video": 1}}
        with patch.dict(os.environ, {"BQI_AUTO_APPROVE_EDITORIAL": "NO"}):
            plan = pipeline.build_plan(config)
        scripts = plan["ideas"][0]["scripts"]
        self.assertTrue(scripts["long_video"]["approval"]["passed"])
        self.assertTrue(scripts["short_video"]["approval"]["passed"])
        self.assertEqual(scripts["long_video"]["approval"]["approval_method"], "automated_quality_gate")


if __name__ == "__main__":
    unittest.main()
