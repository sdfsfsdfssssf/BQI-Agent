import tempfile
import unittest
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import JobStore, PostgresCompatConnection, audit_company, execute, export_content_markdown, export_content_srt, export_editorial_bundle, export_trend_editorial_markdown, media_runtime_capabilities
from ai_provider import complete, status
from research import discover_trends, _clean, match_keywords, is_excluded
from tts_provider import synthesize_vipocket
from piper_tts_provider import synthesize_piper, status as piper_status


class FakeCursorConnection:
    def __init__(self):
        self.statement = None
        self.params = None

    def execute(self, statement, params=()):
        self.statement = statement
        self.params = params
        return self


class PostgresCompatibilityTests(unittest.TestCase):
    def test_sqlite_placeholders_and_insert_ignore_are_translated(self):
        fake = FakeCursorConnection()
        adapter = PostgresCompatConnection(fake)
        adapter.execute(
            "INSERT OR IGNORE INTO scheduled_runs(schedule_key,job_id) VALUES(?,?)",
            ("daily:2026-12-28", "job-1"),
        )
        self.assertEqual(
            fake.statement,
            "INSERT INTO scheduled_runs(schedule_key,job_id) VALUES(%s,%s) ON CONFLICT DO NOTHING",
        )
        self.assertEqual(fake.params, ("daily:2026-12-28", "job-1"))


class TikTokOAuthStateStoreTests(unittest.TestCase):
    def test_oauth_state_is_single_use_and_expires(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "oauth.sqlite3"))
            store.save_tiktok_oauth_state("state-hash", __import__("time").time() + 60)
            self.assertTrue(store.consume_tiktok_oauth_state("state-hash"))
            self.assertFalse(store.consume_tiktok_oauth_state("state-hash"))
            store.save_tiktok_oauth_state("expired-hash", __import__("time").time() - 1)
            self.assertFalse(store.consume_tiktok_oauth_state("expired-hash"))


class TaskEngineTests(unittest.TestCase):
    def test_system_audit_checks_real_company_charter(self):
        report = audit_company()
        self.assertEqual(report["overall"], "passed")
        self.assertEqual(report["passed"], report["total"])

    def test_enqueue_and_execute_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue("system_audit", {})
            self.assertEqual(job["status"], "queued")
            store.finish(job["id"], execute(job))
            saved = store.get(job["id"])
            self.assertEqual(saved["status"], "completed")
            self.assertEqual(saved["result"]["overall"], "passed")

    def test_scheduled_task_is_enqueued_only_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            first = store.enqueue_scheduled("daily:2026-12-22:trend_to_editorial", "trend_to_editorial", {"schedule":"daily"})
            second = store.enqueue_scheduled("daily:2026-12-22:trend_to_editorial", "trend_to_editorial", {"schedule":"daily"})
            self.assertIsNotNone(first)
            self.assertIsNone(second)
            self.assertEqual(len(store.list()), 1)

    def test_schedule_diagnostics_expose_safe_cro_outcome_without_draft_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue_scheduled(
                "daily:2026-12-28:trend_to_editorial",
                "trend_to_editorial",
                {"schedule": "daily", "private_note": "must_not_be_exposed"},
            )
            self.assertEqual(store.schedule_diagnostics()["job_counts_by_status"], {"queued": 1})
            store.claim()
            self.assertEqual(store.schedule_diagnostics()["job_counts_by_status"], {"running": 1})
            store.finish(job["id"], {
                "status": "drafts_created",
                "draft_count": 2,
                "research_summary": {
                    "status": "completed", "sources_checked": 4, "sources_available": 3,
                    "candidate_count": 2, "source_errors": [{"source": "feed", "error": "TimeoutError"}],
                },
                "editorial_drafts": [{"script": "PRIVATE SCRIPT CONTENT"}],
                "publishable": False,
                "publication_status": "draft_only_not_scheduled",
            })
            report = store.schedule_diagnostics()
            self.assertEqual(report["job_counts_by_status"], {"completed": 1})
            summary = report["recent_scheduled_runs"][0]["result_summary"]
            self.assertEqual(summary["draft_count"], 2)
            self.assertEqual(summary["research"]["sources_checked"], 4)
            self.assertFalse(summary["publishable"])
            self.assertNotIn("PRIVATE SCRIPT CONTENT", str(report))
            self.assertNotIn("private_note", str(report))

    def test_schedule_diagnostics_flag_completed_cro_job_without_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue_scheduled(
                "daily:2026-12-29:trend_to_editorial",
                "trend_to_editorial",
                {"schedule": "daily"},
            )
            store.claim()
            with store.connect() as db:
                db.execute("UPDATE jobs SET status='completed',result=NULL WHERE id=?", (job["id"],))
            summary = store.schedule_diagnostics()["recent_scheduled_runs"][0]["result_summary"]
            self.assertFalse(summary["result_available"])
            self.assertFalse(summary["result_parse_ok"])
            self.assertEqual(summary["status"], "result_unavailable")
            self.assertIsNone(summary["draft_count"])

    def test_interrupted_running_job_is_recovered(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue("system_audit", {})
            claimed = store.claim()
            self.assertEqual(claimed["status"], "running")
            self.assertEqual(store.recover_interrupted(), 1)
            recovered = store.get(job["id"])
            self.assertEqual(recovered["status"], "queued")
            self.assertIn("Recovered after worker restart", recovered["error"])

    def test_interrupted_job_at_retry_limit_is_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue("system_audit", {})
            with store.connect() as db:
                db.execute("UPDATE jobs SET status='running',attempts=max_attempts WHERE id=?", (job["id"],))
            self.assertEqual(store.recover_interrupted(), 1)
            self.assertEqual(store.get(job["id"])["status"], "failed")

    def test_cro_to_cco_handoff_creates_drafts_with_provenance_and_rights_hold(self):
        candidates = [{
            "title": "Phim ngắn Trung Quốc gây chú ý",
            "source": "Google Trends RSS — Vietnam",
            "url": "https://example.com/trend",
            "published_at": "2026-12-22",
            "matched_terms": ["phim ngắn", "trung quốc"],
            "relevance_score": 50,
            "rights_status": "research_only_no_media_rights_granted"
        }]
        with patch("engine.discover_trends", return_value={
            "status": "completed", "sources_checked": 4, "sources_available": 4,
            "candidate_count": 1, "candidates": candidates, "source_errors": [],
            "retrieved_at": "2026-12-22T00:00:00+00:00", "market": "VN"
        }):
            result = execute({"kind": "trend_to_editorial", "payload": {"max_drafts": 5}})
        self.assertEqual(result["status"], "drafts_created")
        self.assertEqual(result["draft_count"], 1)
        draft = result["editorial_drafts"][0]
        self.assertEqual(draft["agent_id"], "cco")
        self.assertEqual(draft["trend_evidence"]["url"], "https://example.com/trend")
        self.assertEqual(draft["trend_evidence"]["rights_status"], "research_only_no_media_rights_granted")
        self.assertFalse(result["publishable"])
        self.assertEqual(result["publication_status"], "draft_only_not_scheduled")
        self.assertEqual(draft["separate_formats"]["source_facts_provided"], 0)

    def test_cro_to_cco_handoff_returns_empty_when_no_matching_trends(self):
        with patch("engine.discover_trends", return_value={
            "status": "completed", "sources_checked": 1, "sources_available": 1,
            "candidate_count": 0, "candidates": [], "source_errors": []
        }):
            result = execute({"kind": "trend_to_editorial", "payload": {}})
        self.assertEqual(result["status"], "no_eligible_trends")
        self.assertEqual(result["draft_count"], 0)
        self.assertEqual(result["editorial_drafts"], [])

    def test_export_content_srt_exports_scene_voiceovers_with_valid_timestamps(self):
        job = {"result": {"status": "draft_ready", "topic": "Phim ngắn", "separate_formats": {
            "short": {"scenes": [
                {"time": "00:00-00:04", "voiceover": "Xin chào BQI"},
                {"time": "00:04-00:13", "voiceover": "[Nêu dữ kiện đã xác minh]"},
                {"time": "00:13-00:39", "voiceover": "Đây là phần nội dung."}
            ]},
            "long": {"scenes": [{"time": "00:00-00:20", "voiceover": "Bản dài mở đầu."}]}
        }}}
        srt = export_content_srt(job, "short")
        self.assertIn("00:00:00,000 --> 00:00:04,000", srt)
        self.assertIn("00:00:13,000 --> 00:00:39,000", srt)
        self.assertNotIn("Nêu dữ kiện", srt)
        self.assertIn("2\n00:00:13,000", srt)
        self.assertIn("Bản dài mở đầu.", export_content_srt(job, "long"))

    def test_export_content_srt_rejects_invalid_or_overlapping_scene_times(self):
        job = {"result": {"status": "draft_ready", "separate_formats": {"short": {"scenes": [
            {"time": "00:00-00:05", "voiceover": "Một"},
            {"time": "00:04-00:08", "voiceover": "Hai"}
        ]}}}}
        with self.assertRaisesRegex(ValueError, "subtitle_timeline_invalid"):
            export_content_srt(job, "short")
        with self.assertRaisesRegex(ValueError, "subtitle_format_invalid"):
            export_content_srt(job, "medium")

    def test_export_editorial_bundle_contains_script_subtitles_and_rights_checklist(self):
        import io
        import zipfile
        job = {"id": "job-123", "kind": "trend_to_editorial", "result": {"status": "drafts_created", "editorial_drafts": [{
            "topic": "Phim thử nghiệm",
            "trend_evidence": {"source": "Nguồn mẫu", "url": "https://example.com/source"},
            "separate_formats": {
                "short": {"narration": ["Mở đầu"], "scenes": [{"time": "00:00-00:05", "purpose": "Mở", "voiceover": "Xin chào.", "visual": "Cảnh mẫu", "on_screen_text": "Xin chào"}]},
                "long": {"narration": ["Bản dài"], "scenes": [{"time": "00:00-00:10", "purpose": "Mở", "voiceover": "Bản dài mở đầu.", "visual": "Cảnh", "on_screen_text": ""}]}
            }
        }]}}
        filename, payload = export_editorial_bundle(job, 0)
        self.assertTrue(filename.endswith(".zip"))
        with zipfile.ZipFile(io.BytesIO(payload)) as bundle:
            names = set(bundle.namelist())
            self.assertTrue({"README.md", "script.md", "rights-review.md", "short.srt", "long.srt"}.issubset(names))
            self.assertIn("CHƯA ĐƯỢC CẤP", bundle.read("rights-review.md").decode("utf-8"))
            self.assertIn("00:00:00,000", bundle.read("short.srt").decode("utf-8"))

    def test_export_editorial_bundle_rejects_missing_draft(self):
        with self.assertRaisesRegex(ValueError, "editorial_draft_not_found"):
            export_editorial_bundle({"kind": "trend_to_editorial", "result": {"editorial_drafts": []}}, 0)

    def test_export_trend_editorial_markdown_keeps_sources_and_separate_formats(self):
        job = {"result": {"status": "drafts_created", "editorial_drafts": [{
            "topic": "Phim ngắn Trung Quốc",
            "trend_evidence": {"source": "Public feed", "url": "https://example.org/item", "matched_terms": ["phim ngắn"]},
            "separate_formats": {"short": {"narration": ["Mở đầu"]}, "long": {"narration": ["Mở đầu dài"]}}
        }]}}
        markdown = export_trend_editorial_markdown(job)
        self.assertIn("https://example.org/item", markdown)
        self.assertIn("### Video ngắn", markdown)
        self.assertIn("### Video dài", markdown)
        self.assertIn("CHƯA ĐƯỢC CẤP", markdown)

    def test_export_trend_editorial_markdown_rejects_empty_results(self):
        with self.assertRaisesRegex(ValueError, "trend_editorial_export_not_available"):
            export_trend_editorial_markdown({"result": {"status": "no_eligible_trends"}})

    def test_trend_research_task_returns_source_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue("trend_research", {"agent_id": "cro"})
            self.assertEqual(job["status"], "queued")
            with patch("engine.discover_trends", return_value={"status": "completed", "candidate_count": 0, "candidates": []}):
                result = execute(job)
            self.assertEqual(result["status"], "completed")
            self.assertIn("candidates", result)

    def test_trend_discovery_returns_source_provenance_and_rights_status(self):
        from research import FEEDS
        first = [{"title": "Phim Trung Quốc hot", "source": FEEDS[0][0], "url": "https://example.com/a",
                  "published_at": None, "matched_terms": ["phim"], "rights_status": "research_only_no_media_rights_granted"}]
        with patch("research._read_feed", return_value=first):
            result = discover_trends()
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["sources_available"], 4)
        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(result["candidates"][0]["source"], FEEDS[0][0])
        self.assertEqual(result["candidates"][0]["rights_status"], "research_only_no_media_rights_granted")

    def test_trend_discovery_reports_unavailable_sources_without_inventing_results(self):
        with patch("research._read_feed", side_effect=OSError("offline")):
            result = discover_trends()
        self.assertEqual(result["status"], "source_unavailable")
        self.assertEqual(result["candidate_count"], 0)
        self.assertEqual(len(result["source_errors"]), 4)

    def test_cro_normalizes_feed_whitespace_and_vietnamese_diacritics(self):
        self.assertEqual(_clean("  phim" + chr(10) + "  Trung" + chr(9) + "Quốc  "), "phim Trung Quốc")
        self.assertIn("trung quốc", match_keywords("PHIM TRUNG QUỐC đang gây chú ý"))
        self.assertIn("ngôn tình", match_keywords("Phim NGON TINH mới"))
        self.assertEqual(match_keywords("kết quả bóng đá hôm nay"), [])
        self.assertIn("bóng đá", is_excluded("Kết quả bóng đá hôm nay"))
        self.assertIn("chính trị", is_excluded("Tin chính trị mới"))
        self.assertIn("công nghệ", is_excluded("Điện thoại và công nghệ"))
        self.assertEqual(is_excluded("Phim ngôn tình Trung Quốc"), [])


    def test_unknown_task_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            with self.assertRaises(ValueError):
                store.enqueue("publish_to_tiktok", {})

    def test_content_brief_is_draft_and_requires_topic(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue("content_brief", {"topic": "Tình huống phim ngắn"})
            result = execute(job)
            self.assertEqual(result["status"], "draft_ready")
            self.assertEqual(result["publication_status"], "draft_only_not_scheduled")
            self.assertIn("media_rule", result)
            self.assertIn("short", result["separate_formats"])
            self.assertIn("long", result["separate_formats"])
            self.assertTrue(result["fact_check_required"])
            with self.assertRaisesRegex(ValueError, "topic_required"):
                execute({"kind": "content_brief", "payload": {}})

    def test_content_brief_builds_separate_narration_scripts_without_inventing_facts(self):
        result = execute({"kind": "content_brief", "payload": {"topic": "một bộ phim ngắn", "verified_facts": ["Nhân vật chính trở về quê nhà."]}})
        formats = result["separate_formats"]
        self.assertEqual(formats["short"]["duration_seconds"], "35-55")
        self.assertEqual(formats["long"]["duration_minutes"], "3-5")
        self.assertTrue(any("Nhân vật chính trở về quê nhà." in line for line in formats["short"]["narration"]))
        self.assertTrue(formats["fact_check_required"])
        self.assertEqual(formats["short"]["aspect_ratio"], "9:16")
        self.assertEqual(formats["long"]["aspect_ratio"], "16:9")
        self.assertTrue(formats["short"]["scenes"])
        self.assertIn("on_screen_text", formats["short"]["scenes"][0])
        self.assertFalse(formats["fact_check_verified_by_reviewer"])
        self.assertFalse(formats["publishable"])
        empty = execute({"kind": "content_brief", "payload": {"topic": "một câu chuyện"}})
        self.assertIn("CHƯA CÓ DỮ KIỆN", " ".join(empty["separate_formats"]["short"]["narration"]))

    def test_editorial_draft_exports_short_and_long_markdown(self):
        job = {"kind": "content_brief", "payload": {"topic": "Phim ngắn"}, "result": execute({
            "kind": "content_brief", "payload": {"topic": "Phim ngắn", "verified_facts": ["Nhân vật trở về nhà."]}
        })}
        exported = export_content_markdown(job)
        self.assertIn("Video ngắn (35–55 giây)", exported)
        self.assertIn("Video dài (3–5 phút)", exported)
        self.assertIn("Nhân vật trở về nhà.", exported)
        self.assertIn("Chưa lên lịch", exported)
        self.assertIn("Hình ảnh:", exported)
        self.assertIn("Chữ màn hình:", exported)
        self.assertIn("00:00-00:04", exported)
        self.assertGreater(exported.count("\n"), 10)
        self.assertNotIn("\\n", exported)

    def test_ai_content_brief_exports_markdown_and_both_subtitle_tracks(self):
        brief = {
            "status": "draft_ready", "topic": "AI script export",
            "publication_status": "draft_only_not_scheduled",
            "voiceover_direction": "Tiếng Việt tự nhiên.",
            "separate_formats": {
                "short": {"narration": ["Lời ngắn"], "scene_plan": ["Mở"],
                          "scenes": [{"time": "00:00-00:40", "purpose": "Mở",
                                      "visual": "Đồ họa", "voiceover": "Lời ngắn",
                                      "on_screen_text": "Bản nháp"}]},
                "long": {"narration": ["Lời dài"], "scene_plan": ["Mở rộng"],
                         "scenes": [{"time": "00:00-03:20", "purpose": "Mở rộng",
                                     "visual": "Đồ họa", "voiceover": "Lời dài",
                                     "on_screen_text": "Bản nháp"}]},
            },
        }
        job = {"id": "ai-export-test", "kind": "ai_content_brief",
               "payload": {"topic": "AI script export"}, "result": brief}
        markdown = export_content_markdown(job)
        self.assertIn("AI script export", markdown)
        self.assertIn("Lời ngắn", markdown)
        self.assertIn("Lời dài", markdown)
        self.assertIn("Chưa lên lịch", markdown)
        self.assertIn("00:00-03:20", markdown)
        self.assertIn("00:00:00,000 --> 00:00:40,000", export_content_srt(job, "short"))
        self.assertIn("00:00:00,000 --> 00:03:20,000", export_content_srt(job, "long"))

    def test_ai_content_brief_exports_complete_zip_bundle(self):
        import io
        import zipfile
        brief = {
            "status": "draft_ready", "topic": "AI script export",
            "publication_status": "draft_only_not_scheduled",
            "voiceover_direction": "Tiếng Việt tự nhiên.",
            "separate_formats": {
                "short": {"narration": ["Lời ngắn"], "scene_plan": ["Mở"],
                          "scenes": [{"time": "00:00-00:40", "purpose": "Mở",
                                      "visual": "Đồ họa", "voiceover": "Lời ngắn",
                                      "on_screen_text": "Bản nháp"}]},
                "long": {"narration": ["Lời dài"], "scene_plan": ["Mở rộng"],
                         "scenes": [{"time": "00:00-03:20", "purpose": "Mở rộng",
                                     "visual": "Đồ họa", "voiceover": "Lời dài",
                                     "on_screen_text": "Bản nháp"}]},
            },
        }
        job = {"id": "ai-export-test", "kind": "ai_content_brief",
               "payload": {"topic": "AI script export"}, "result": brief}
        filename, body = export_editorial_bundle(job)
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            names = set(archive.namelist())
            self.assertIn("script.md", names)
            self.assertIn("short.srt", names)
            self.assertIn("long.srt", names)
            self.assertIn("rights-review.md", names)
            self.assertEqual(filename, "ai-script-export.zip")
            self.assertIn("CHƯA ĐƯỢC CẤP", archive.read("rights-review.md").decode("utf-8"))
            self.assertIn("Lời dài", archive.read("script.md").decode("utf-8"))

    def test_pipeline_exports_embedded_editorial_brief(self):
        result = execute({"kind": "content_pipeline", "payload": {"topic": "Tình huống phim"}})
        exported = export_content_markdown({"kind": "content_pipeline", "payload": {}, "result": result})
        self.assertIn("# BQI.P11", exported)
        self.assertIn("BẮT BUỘC", exported)

    def test_content_pipeline_creates_draft_but_blocks_publication(self):
        result = execute({"kind": "content_pipeline", "payload": {"topic": "Tình huống phim ngắn"}})
        self.assertEqual(result["status"], "draft_ready_rights_blocked")
        self.assertFalse(result["publishable"])
        self.assertEqual(result["publication_status"], "blocked_not_scheduled")
        self.assertEqual(result["editorial_brief"]["status"], "draft_ready")
        self.assertFalse(result["rights_gate"]["publishable"])
        with self.assertRaisesRegex(ValueError, "topic_required"):
            execute({"kind": "content_pipeline", "payload": {}})

    def test_rights_review_never_auto_clears_unverified_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue("rights_review", {"rights_owner": "Studio"})
            result = execute(job)
            self.assertFalse(result["publishable"])
            self.assertEqual(result["status"], "manual_verification_required")
            self.assertIn("Bằng chứng giấy phép/hợp đồng", result["missing_evidence"])

    def test_quality_review_blocks_without_all_required_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue("quality_review", {"script": "Lời dẫn tiếng Việt"})
            result = execute(job)
            self.assertFalse(result["publishable"])
            self.assertEqual(result["status"], "blocked")
            with patch("engine.inspect_rendered_video", return_value={
                "passed": True, "resolution": "1080x1920", "audio_stream_present": True,
                "subtitle_streams": 0, "video_codec": "h264", "audio_codec": "aac"
            }):
                passed = execute({"kind": "quality_review", "payload": {
                    "script": "Lời dẫn", "fact_check_verified_by_reviewer": True,
                    "fact_check_source_urls": ["https://example.org/official-source"],
                    "audio_checked": True, "media_rights_cleared": True,
                    "rights_evidence": {"rights_owner": "Studio", "license_scope": "TikTok Vietnam",
                        "commercial_use": "Allowed", "derivative_use": "Voiceover and editing allowed",
                        "territory": "Vietnam", "proof_reference": "https://example.org/license"},
                    "export_checked": True, "render_job_id": "a" * 12
                }})
            self.assertTrue(passed["publishable"])
            self.assertTrue(passed["render_technical_report"]["passed"])

    def test_quality_review_blocks_when_real_render_is_missing(self):
        with patch("engine.inspect_rendered_video", side_effect=ValueError("rendered_video_not_found")):
            result = execute({"kind": "quality_review", "payload": {
                "script": "Lời dẫn", "fact_check_verified_by_reviewer": True,
                "fact_check_source_urls": ["https://example.org/official-source"],
                "audio_checked": True, "media_rights_cleared": True,
                "export_checked": True, "render_job_id": "b" * 12
            }})
        self.assertFalse(result["publishable"])
        self.assertIn("actual_render_file_technical_qa", result["failed_checks"])
        self.assertIn("documented_media_license_evidence_complete", result["failed_checks"])

    def test_quality_review_requires_documented_media_license_evidence(self):
        with patch("engine.inspect_rendered_video", return_value={
            "passed": True, "resolution": "1080x1920", "audio_stream_present": True,
            "subtitle_streams": 0, "video_codec": "h264", "audio_codec": "aac"
        }):
            result = execute({"kind": "quality_review", "payload": {
                "script": "Lời dẫn", "fact_check_verified_by_reviewer": True,
                "fact_check_source_urls": ["https://example.org/official-source"],
                "audio_checked": True, "media_rights_cleared": True,
                "export_checked": True, "render_job_id": "d" * 12
            }})
        self.assertFalse(result["publishable"])
        self.assertEqual(len(result["rights_evidence_missing"]), 6)
        self.assertIn("documented_media_license_evidence_complete", result["failed_checks"])

    def test_quality_review_requires_fact_check_confirmation_and_source_urls(self):
        with patch("engine.inspect_rendered_video", return_value={
            "passed": True, "resolution": "1080x1920", "audio_stream_present": True,
            "subtitle_streams": 0, "video_codec": "h264", "audio_codec": "aac"
        }):
            result = execute({"kind": "quality_review", "payload": {
                "script": "Lời dẫn", "audio_checked": True,
                "media_rights_cleared": True, "export_checked": True,
                "render_job_id": "c" * 12,
                "fact_check_verified_by_reviewer": True,
                "fact_check_source_urls": ["khong-phai-url"]
            }})
        self.assertFalse(result["publishable"])
        self.assertIn("fact_check_source_references_present", result["failed_checks"])
        self.assertIn("fact_check_confirmed_by_reviewer", [
            item["name"] for item in result["checks"]
        ])

    def test_growth_and_revenue_reports_never_invent_metrics(self):
        growth = execute({"kind": "growth_report", "payload": {}})
        revenue = execute({"kind": "revenue_report", "payload": {}})
        self.assertIsNone(growth["metrics"])
        self.assertIsNone(revenue["revenue_vnd"])

    def test_media_runtime_diagnostics_are_local_and_cost_free(self):
        report = media_runtime_capabilities()
        self.assertIn(report["status"], ("render_toolchain_available", "render_toolchain_incomplete"))
        self.assertTrue(report["checks_are_local_only"])
        self.assertIn("ffmpeg", report["binaries"])
        self.assertIn("edge_tts", report["python_modules"])
        self.assertIn("vipocket_tts_ready", report)
        self.assertEqual(
            report["voice_synthesis_ready"],
            report["vipocket_tts_ready"] or report["donglao_tts_ready"] or report["vieneu_tts_ready"],
        )
        self.assertIn("vieneu_prerequisites", report)
        self.assertIn("piper_remote_tts_configured", report)
        self.assertIn("detected_but_unintegrated_voice_tools", report)
        self.assertIn("phonemizer_cli", report["vipocket_prerequisites"])
        self.assertIn("rust_toolchain", report["vipocket_prerequisites"])
        self.assertIn("onnxruntime", report["vipocket_prerequisites"])
        self.assertIn("không cần Node", report["note"])
        self.assertIn("không tải phần mềm", report["note"])


    def test_remote_piper_configuration_is_not_misreported_as_local_voice_engine(self):
        with patch("engine.piper_remote_status", return_value={"configured": True}), patch("engine.shutil.which", return_value=None), patch("engine.importlib.util.find_spec", return_value=None), patch.object(Path, "is_file", return_value=False):
            report = media_runtime_capabilities()
        self.assertTrue(report["piper_remote_tts_configured"])
        self.assertFalse(report["voice_synthesis_ready"])

    def test_piper_remote_status_never_exposes_token(self):
        with patch.dict("os.environ", {"BQI_PIPER_TTS_URL": "https://bqi-tts.onrender.com", "BQI_PIPER_TTS_TOKEN": "secret-value"}, clear=True):
            report = piper_status()
            self.assertTrue(report["configured"])
            self.assertEqual(report["endpoint_host"], "bqi-tts.onrender.com")
            self.assertNotIn("secret-value", str(report))

    def test_piper_remote_synthesis_validates_wav_and_saves_audio(self):
        import io
        import wave
        from unittest.mock import patch
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(22050)
            wav.writeframes(bytes(44100))
        class FakeResponse:
            status = 200
            headers = {"Content-Type": "audio/wav"}
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, size): return buffer.getvalue()
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {
            "BQI_PIPER_TTS_URL": "https://bqi-tts.onrender.com",
            "BQI_PIPER_TTS_TOKEN": "test-secret"
        }, clear=True), patch("piper_tts_provider.urllib.request.urlopen", return_value=FakeResponse()):
            result = synthesize_piper("Xin chào BQI", "a" * 12, 4, tmp)
            self.assertEqual(result["status"], "audio_generated_remote")
            self.assertEqual(result["voice_name"], "Yến Nhi · Nam · Nữ")
            self.assertTrue(Path(result["audio_path"]).is_file())
            self.assertEqual(result["duration_seconds"], 1.0)

    def test_piper_remote_rejects_unapproved_voice_before_network(self):
        with self.assertRaisesRegex(ValueError, "piper_voice_not_allowed"):
            synthesize_piper("Xin chào", "a" * 12, 99)

    def test_vieneu_task_is_registered_and_fails_closed_when_disabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue("tts_render_vieneu", {"text": "Xin chào BQI", "voice_id": "Kim Thanh"})
            with patch.dict("os.environ", {"BQI_VIENEU_ENABLED": ""}, clear=False):
                with self.assertRaisesRegex(RuntimeError, "vieneu_tts_disabled"):
                    execute(job)

    def test_vieneu_adapter_rejects_unapproved_voice(self):
        from vieneu_tts_provider import synthesize_vieneu
        with patch.dict("os.environ", {"BQI_VIENEU_ENABLED": "1"}, clear=False), patch("vieneu_tts_provider._memory_limit_bytes", return_value=3 * 1024 * 1024 * 1024):
            with self.assertRaisesRegex(ValueError, "vieneu_voice_not_allowed"):
                synthesize_vieneu("Xin chào", "a" * 12, "giọng người nổi tiếng")

    def test_vieneu_adapter_blocks_when_memory_limit_is_below_safe_minimum(self):
        from vieneu_tts_provider import synthesize_vieneu
        with patch.dict("os.environ", {"BQI_VIENEU_ENABLED": "1"}, clear=False), patch("vieneu_tts_provider._memory_limit_bytes", return_value=512 * 1024 * 1024):
            with self.assertRaisesRegex(RuntimeError, "vieneu_memory_below_safe_minimum"):
                synthesize_vieneu("Xin chào", "a" * 12, "Kim Thanh")

    def test_vieneu_adapter_generates_valid_48khz_wav_with_preset_voice(self):
        import wave
        from vieneu_tts_provider import synthesize_vieneu
        class FakeEngine:
            def infer(self, text, voice):
                self.last_voice = voice
                return b"audio"
            def save(self, audio, output_path):
                with wave.open(output_path, "wb") as wav:
                    wav.setnchannels(1)
                    wav.setsampwidth(2)
                    wav.setframerate(48000)
                    wav.writeframes(b"\\x00\\x00" * 4800)
        fake = FakeEngine()
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict("os.environ", {"BQI_VIENEU_ENABLED": "1"}, clear=False), patch("vieneu_tts_provider._memory_limit_bytes", return_value=3 * 1024 * 1024 * 1024), patch("vieneu_tts_provider._engine", return_value=fake):
                result = synthesize_vieneu("Xin chào BQI", "a" * 12, "Kim Thanh", tmp)
                self.assertEqual(result["status"], "audio_generated_local")
                self.assertEqual(result["sample_rate"], 48000)
                self.assertEqual(result["voice_id"], "Kim Thanh")
                self.assertFalse(result["publishable"])
                self.assertTrue(Path(result["audio_path"]).is_file())

    def test_vieneu_adapter_fails_closed_when_memory_is_unknown(self):
        from vieneu_tts_provider import synthesize_vieneu
        with patch.dict("os.environ", {"BQI_VIENEU_ENABLED": "1"}, clear=False), patch("vieneu_tts_provider._memory_limit_bytes", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "vieneu_memory_below_safe_minimum"):
                synthesize_vieneu("Xin chào", "a" * 12, "Kim Thanh")

    def test_tts_provider_rejects_empty_text_before_loading_optional_runtime(self):
        with self.assertRaisesRegex(ValueError, "tts_text_required_or_too_long"):
            synthesize_vipocket("", "test123")

    def test_tts_provider_rejects_invalid_job_id(self):
        with self.assertRaisesRegex(ValueError, "invalid_job_id"):
            synthesize_vipocket("Xin chào", "../escape")

    def test_tts_task_is_registered_but_fails_closed_without_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            job = store.enqueue("tts_render", {"text": "Xin chào BQI"})
            self.assertEqual(job["status"], "queued")
            with patch("tts_provider.shutil.which", return_value=None):
                with self.assertRaisesRegex(RuntimeError, "vipocket_phonemizer_not_installed"):
                    execute(job)

    def test_transient_task_failures_use_progressive_retry_backoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(str(Path(tmp) / "jobs.sqlite3"))
            store.enqueue("ai_task", {"prompt": "test"})
            with patch("engine.time.sleep") as sleep:
                first = store.claim()
                store.fail(first)
                self.assertEqual(store.get(first["id"])["status"], "queued")
                sleep.assert_called_once_with(10)

                second = store.claim()
                store.fail(second)
                self.assertEqual(store.get(first["id"])["status"], "queued")
                self.assertEqual(sleep.call_args_list[-1].args, (30,))

                third = store.claim()
                store.fail(third)
                self.assertEqual(store.get(first["id"])["status"], "failed")
                self.assertEqual(sleep.call_count, 2)

    def test_ai_provider_missing_key_fails_closed(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "ai_provider_not_configured"):
                complete("hello")

    def test_ai_provider_status_never_exposes_secret(self):
        with patch.dict("os.environ", {"AI_API_KEY":"secret-value","AI_MODEL":"test-model"}, clear=True):
            result = status()
            self.assertTrue(result["configured"])
            self.assertNotIn("secret-value", str(result))




    def test_ai_content_permanent_gate_failure_is_not_retried(self):
        from engine import Worker
        class FakeStore:
            def __init__(self):
                self.claimed = False
                self.calls = []
                self.worker = None
            def claim(self):
                if self.claimed:
                    return None
                self.claimed = True
                return {"id": "ai-job", "kind": "ai_content_brief", "payload": {}, "attempts": 1}
            def fail(self, job, allow_retry=True):
                self.calls.append(allow_retry)
                self.worker.stop_event.set()
        store = FakeStore()
        worker = Worker(store)
        store.worker = worker
        with patch("engine.execute", side_effect=RuntimeError("ai_free_tier_not_confirmed")):
            worker.run()
        self.assertEqual(store.calls, [False])

    def test_ai_content_brief_fails_closed_without_free_tier_confirmation(self):
        from engine import ai_content_brief
        with patch.dict("os.environ", {"BQI_AI_FREE_TIER_CONFIRMED": ""}, clear=False), patch("engine.ai_complete") as call:
            with self.assertRaisesRegex(RuntimeError, "ai_free_tier_not_confirmed"):
                ai_content_brief({"topic": "Phim ngắn", "confirm_free_ai_call": True})
            call.assert_not_called()

    def test_ai_content_brief_requires_per_run_consent_and_source_urls(self):
        from engine import ai_content_brief
        with patch.dict("os.environ", {"BQI_AI_FREE_TIER_CONFIRMED": "1"}, clear=False), patch("engine.ai_complete") as call:
            with self.assertRaisesRegex(ValueError, "explicit_ai_generation_confirmation_required"):
                ai_content_brief({"topic": "Phim ngắn"})
            with self.assertRaisesRegex(ValueError, "source_urls_required_for_verified_facts"):
                ai_content_brief({"topic": "Phim ngắn", "confirm_free_ai_call": True, "verified_facts": ["Một dữ kiện"]})
            call.assert_not_called()

    def test_ai_content_brief_validates_json_and_returns_non_publishable_short_long_drafts(self):
        import json
        from engine import ai_content_brief
        short_times = [("00:00", "00:10"), ("00:10", "00:20"), ("00:20", "00:30"), ("00:30", "00:40")]
        long_times = [("00:00", "00:40"), ("00:40", "01:20"), ("01:20", "02:00"), ("02:00", "02:40"), ("02:40", "03:20")]
        short_scenes = [
            {"time": f"{start}-{end}", "purpose": f"Cảnh {i}", "visual": "Đồ họa nguyên bản", "voiceover": "Chỉ dùng dữ kiện được cung cấp.", "on_screen_text": "Bản nháp"}
            for i, (start, end) in enumerate(short_times)
        ]
        long_scenes = [
            {"time": f"{start}-{end}", "purpose": f"Cảnh dài {i}", "visual": "Đồ họa nguyên bản", "voiceover": "Cần kiểm chứng.", "on_screen_text": "Bản nháp"}
            for i, (start, end) in enumerate(long_times)
        ]
        response = json.dumps({
            "hook": "Một chủ đề đáng chú ý",
            "short_narration": ["Mở", "Bối cảnh", "Dữ kiện", "Kết"],
            "long_narration": ["Mở", "Bối cảnh", "Dữ kiện", "Phân tích", "Kết"],
            "short_scenes": short_scenes, "long_scenes": long_scenes,
        }, ensure_ascii=False)
        with patch.dict("os.environ", {"BQI_AI_FREE_TIER_CONFIRMED": "true"}, clear=False), patch("engine.ai_complete", return_value=response) as call:
            result = ai_content_brief({
                "topic": "Phim ngắn", "verified_facts": ["Nhân vật trở về quê nhà."],
                "fact_check_source_urls": ["https://example.org/source"], "confirm_free_ai_call": True,
            })
        self.assertEqual(result["status"], "draft_ready")
        self.assertTrue(result["ai_generated"])
        self.assertFalse(result["publishable"])
        self.assertFalse(result["fact_check_verified_by_reviewer"])
        self.assertEqual(result["publication_status"], "draft_only_not_scheduled")
        self.assertEqual(len(result["separate_formats"]["short"]["scenes"]), 4)
        self.assertEqual(len(result["separate_formats"]["long"]["scenes"]), 5)
        call.assert_called_once()

    def test_ai_content_brief_rejects_malformed_ai_scene_timeline(self):
        import json
        from engine import ai_content_brief
        response = json.dumps({
            "hook": "Hook", "short_narration": ["A"], "long_narration": ["B"],
            "short_scenes": [{"time": "00:00-00:04", "purpose": "Mở", "visual": "Đồ họa", "voiceover": "Lời", "on_screen_text": "Chữ"}] * 4,
            "long_scenes": [{"time": "00:00-00:10", "purpose": "Mở", "visual": "Đồ họa", "voiceover": "Lời", "on_screen_text": "Chữ"}] * 5,
        }, ensure_ascii=False)
        with patch.dict("os.environ", {"BQI_AI_FREE_TIER_CONFIRMED": "1"}, clear=False), patch("engine.ai_complete", return_value=response):
            with self.assertRaisesRegex(RuntimeError, "ai_content_scene_timeline_invalid"):
                ai_content_brief({"topic": "Phim", "confirm_free_ai_call": True})


class ContentPipelineOrchestrationTests(unittest.TestCase):
    def test_pipeline_renders_when_both_uploaded_assets_are_supplied(self):
        job = {
            "id": "a" * 12,
            "kind": "content_pipeline",
            "payload": {
                "topic": "Phim ngắn tình cảm",
                "video_asset_ids": ["b" * 24],
                "audio_asset_id": "c" * 24,
            },
        }
        rendered = {
            "status": "rendered_not_published",
            "video_path": "/tmp/bqi_media/exports/" + ("a" * 12) + ".mp4",
            "technical_qa": {"passed": True},
            "publishable": False,
        }
        with patch("engine.render_vertical_video", return_value=rendered) as render:
            with patch("engine.inspect_rendered_video", return_value={"passed": True}):
                result = execute(job)
        render.assert_called_once_with(
            {"video_asset_ids": ["b" * 24], "video_asset_id": None, "audio_asset_id": "c" * 24},
            "a" * 12,
        )
        self.assertEqual(result["status"], "draft_ready_with_render")
        self.assertEqual(result["render"], rendered)
        self.assertEqual(result["quality_gate"]["status"], "blocked")
        self.assertFalse(result["publishable"])
        self.assertEqual(result["publication_status"], "blocked_not_scheduled")

    def test_pipeline_rejects_partial_media_inputs(self):
        job = {
            "id": "a" * 12,
            "kind": "content_pipeline",
            "payload": {"topic": "Phim ngắn", "video_asset_ids": ["b" * 24]},
        }
        with self.assertRaisesRegex(ValueError, "video_and_audio_assets_must_be_provided_together"):
            execute(job)

if __name__ == "__main__":
    unittest.main()
