import hashlib
import json
import tempfile
import time
import unittest
from pathlib import Path

from bqi_agent import control_tower


def _write_matching_qc(preview, passed=True):
    payload = preview.read_bytes()
    video_format = "short" if "short" in preview.stem else "long"
    width, height = (1080, 1920) if video_format == "short" else (1920, 1080)
    checks = {key: True for key in (
        "has_video", "orientation_matches", "resolution_at_least_720p",
        "resolution_matches_render_target", "duration_positive", "has_audio",
        "audio_duration_matches_video", "has_embedded_subtitles",
        "subtitle_duration_matches_video", "h264_video"
    )}
    report = {"file": str(preview.resolve()), "file_size_bytes": len(payload),
              "sha256": hashlib.sha256(payload).hexdigest(), "passed_preview_technical_qc": passed,
              "format": video_format, "width": width, "height": height,
              "video_codec": "h264", "audio_codec": "aac",
              "subtitle_codec": "mov_text", "checks": checks}
    preview.with_suffix(".qc.json").write_text(json.dumps(report), encoding="utf-8")
    voice = preview.with_suffix(".voice.wav")
    subtitle = preview.with_suffix(".srt")
    voice.write_bytes(b"voice-fixture")
    subtitle.write_text("1\n00:00:00,000 --> 00:00:01,000\nVietnamese line\n", encoding="utf-8")


class ControlTowerTests(unittest.TestCase):
    def setUp(self):
        self.original_state = dict(control_tower._STATE)
        self.original_events = list(control_tower._EVENTS)
        self.original_agents = [dict(agent) for agent in control_tower._AGENTS]

    def tearDown(self):
        with control_tower._LOCK:
            control_tower._STATE.clear()
            control_tower._STATE.update(self.original_state)
            control_tower._EVENTS[:] = self.original_events
            control_tower._AGENTS[:] = self.original_agents

    def test_http_responses_include_browser_security_headers(self):
        from io import BytesIO
        from unittest.mock import Mock

        handler = control_tower.Handler.__new__(control_tower.Handler)
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        handler.wfile = BytesIO()
        handler._send(200, b"ok", "text/plain")
        headers = {call.args[0]: call.args[1] for call in handler.send_header.call_args_list}
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        self.assertEqual(headers["Cross-Origin-Resource-Policy"], "same-origin")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Permissions-Policy"], "camera=(), microphone=(), geolocation=()")

    def test_local_request_guard_accepts_local_hosts_and_same_origin(self):
        self.assertTrue(control_tower._request_is_local({
            "Host": "127.0.0.1:8765",
            "Origin": "http://127.0.0.1:8765",
        }))
        self.assertTrue(control_tower._request_is_local({"Host": "localhost:8765"}))
        # Read-only requests may omit Origin for local non-browser clients.
        self.assertTrue(control_tower._request_is_local({"Host": "127.0.0.1:8765"}))
        # State-changing requests must prove same-origin explicitly.
        self.assertFalse(control_tower._request_is_local(
            {"Host": "127.0.0.1:8765"}, require_origin=True
        ))
        self.assertTrue(control_tower._request_is_local(
            {"Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:8765"},
            require_origin=True,
        ))

    def test_local_request_guard_rejects_cross_origin_and_unexpected_host(self):
        self.assertFalse(control_tower._request_is_local({
            "Host": "127.0.0.1:8765",
            "Origin": "https://attacker.example",
        }))
        self.assertFalse(control_tower._request_is_local({
            "Host": "attacker.example",
        }))
        self.assertFalse(control_tower._request_is_local({
            "Host": "127.0.0.1:8765",
            "Origin": "null",
        }))

    def test_dashboard_exposes_release_audit_readiness_separately(self):
        self.assertIn('id="auditStatus"', control_tower._PAGE)
        self.assertIn('id="privateReady"', control_tower._PAGE)
        self.assertIn('id="publicReady"', control_tower._PAGE)
        self.assertIn('id="auditReasons"', control_tower._PAGE)
        self.assertIn('id="auditReasonCount"', control_tower._PAGE)
        self.assertIn('Array.isArray(audit.reasons)', control_tower._PAGE)
        self.assertIn('result.release_audit', control_tower._PAGE)
        self.assertIn('_run_release_audit', control_tower.__dict__.get("_run_pipeline").__code__.co_names)

    def test_release_audit_helper_persists_and_returns_both_report_paths(self):
        from unittest.mock import patch
        from scripts import release_audit

        expected = {
            "status": "blocked",
            "publish_private_ready": False,
            "publish_public_ready": False,
            "reasons": ["missing source approval"],
        }
        with tempfile.TemporaryDirectory() as tmp:
            plan_path = Path(tmp) / "plan-test.json"
            plan_path.write_text("{}", encoding="utf-8")
            json_path = Path(tmp) / "release-readiness.json"
            markdown_path = Path(tmp) / "release-readiness.md"
            with patch.object(release_audit, "build_release_audit", return_value=expected) as build:
                with patch.object(release_audit, "write_report", return_value=(json_path, markdown_path)) as write:
                    result = control_tower._run_release_audit(plan_path)

        self.assertEqual(result["status"], "blocked")
        self.assertFalse(result["publish_private_ready"])
        self.assertFalse(result["publish_public_ready"])
        self.assertEqual(result["json_report"], str(json_path))
        self.assertEqual(result["markdown_report"], str(markdown_path))
        build.assert_called_once()
        write.assert_called_once_with(expected, output_dir=Path(tmp))

    def test_dashboard_discloses_that_it_does_not_upload(self):
        self.assertIn("VIP Operations Center", control_tower._PAGE)
        self.assertIn("hai nhánh sản xuất Long và Short hiện chạy song song", control_tower._PAGE)
        self.assertIn("Các agent khác chưa được tách thành tiến trình độc lập", control_tower._PAGE)
        self.assertIn("Không tự đăng YouTube", control_tower._PAGE)
        self.assertIn("publishing", control_tower._PAGE)
        self.assertIn("Parallel department lanes", control_tower._PAGE)
        self.assertIn("Parallel worker execution", control_tower._PAGE)
        self.assertIn("workerGrid", control_tower._PAGE)

    def test_observed_stage_updates_progress_only_during_run(self):
        with control_tower._LOCK:
            control_tower._STATE.update(status="running", progress=1)
        control_tower._observe("render: started")
        snapshot = control_tower._snapshot()
        self.assertEqual(snapshot["progress"], 70)
        self.assertEqual(snapshot["phase"], "Video editing and render")
        engineer = next(a for a in snapshot["agents"] if a["name"] == "VIDEO ENGINEER")
        self.assertEqual(engineer["state"], "active")

    def test_stage_output_does_not_change_idle_progress(self):
        with control_tower._LOCK:
            control_tower._STATE.update(status="idle", progress=0, phase="Standby")
        control_tower._observe("upload: started")
        snapshot = control_tower._snapshot()
        self.assertEqual(snapshot["progress"], 0)
        self.assertEqual(snapshot["phase"], "Standby")

    def test_snapshot_has_eight_department_lanes(self):
        self.assertEqual(len(control_tower._snapshot()["agents"]), 8)

    def test_worker_report_maps_concurrent_stages_to_their_departments(self):
        from types import SimpleNamespace
        with control_tower._LOCK:
            control_tower._STATE["workers"] = {}

        def report(task_id, status):
            control_tower._report_worker(SimpleNamespace(
                task_id=task_id, status=status, attempts=1, error=None
            ))
            return control_tower._snapshot()

        snapshot = report("long_download", "running")
        self.assertEqual(snapshot["workers"]["long_download"]["status"], "running")
        self.assertEqual(next(a for a in snapshot["agents"] if a["name"] == "SOURCE AUDITOR")["state"], "active")
        self.assertEqual(next(a for a in snapshot["agents"] if a["name"] == "VIDEO ENGINEER")["state"], "standby")

        snapshot = report("short_voice", "running")
        self.assertEqual(next(a for a in snapshot["agents"] if a["name"] == "SOURCE AUDITOR")["state"], "active")
        self.assertEqual(next(a for a in snapshot["agents"] if a["name"] == "VIETNAMESE VOICE")["state"], "active")

        snapshot = report("long_download", "succeeded")
        self.assertEqual(next(a for a in snapshot["agents"] if a["name"] == "SOURCE AUDITOR")["state"], "standby")
        self.assertEqual(next(a for a in snapshot["agents"] if a["name"] == "VIETNAMESE VOICE")["state"], "active")

        snapshot = report("short_render", "running")
        self.assertEqual(next(a for a in snapshot["agents"] if a["name"] == "VIDEO ENGINEER")["state"], "active")
        snapshot = report("long_qc_manifest", "running")
        self.assertEqual(next(a for a in snapshot["agents"] if a["name"] == "QUALITY CONTROL")["state"], "active")

        for task_id in ("short_voice", "short_render", "long_qc_manifest"):
            report(task_id, "succeeded")
        snapshot = control_tower._snapshot()
        for agent_name in ("SOURCE AUDITOR", "VIETNAMESE VOICE", "VIDEO ENGINEER", "QUALITY CONTROL"):
            self.assertEqual(next(a for a in snapshot["agents"] if a["name"] == agent_name)["state"], "standby")
        with control_tower._LOCK:
            control_tower._STATE["workers"] = {}


    def test_pipeline_without_fresh_rendered_pair_is_reported_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = control_tower._inspect_release_outputs(tmp, time.time() - 1)
        self.assertEqual(result["status"], "blocked_no_verified_long_short_pair")

    def test_release_ready_requires_fresh_long_and_short_mp4_and_qc(self):
        with tempfile.TemporaryDirectory() as tmp:
            production = Path(tmp) / "production"
            production.mkdir()
            for fmt in ("long", "short"):
                preview = production / f"{fmt}.mp4"
                preview.write_bytes(b"valid-test-media-" + fmt.encode())
                source_file = production / f"{fmt}-source.mp4"
                source_file.write_bytes(b"real-source-fixture-" + fmt.encode())
                source_hash = hashlib.sha256(source_file.read_bytes()).hexdigest()
                _write_matching_qc(preview)
                manifest = production / f"idea-01-{fmt}-manifest.json"
                manifest.write_text(json.dumps({
                    "render_status": "original_source_video_edited_with_vietnamese_voice",
                    "script_sha256": "c" * 64,
                    "voice_file": str(preview.with_suffix(".voice.wav")),
                    "voice_size_bytes": len(b"voice-fixture"),
                    "voice_sha256": hashlib.sha256(b"voice-fixture").hexdigest(),
                    "subtitle_sidecar": str(preview.with_suffix(".srt")),
                    "subtitle_size_bytes": preview.with_suffix(".srt").stat().st_size,
                    "subtitle_sha256": hashlib.sha256(preview.with_suffix(".srt").read_bytes()).hexdigest(),
                    "preview_file": str(preview),
                    "source_video_metadata": {
                        "platform": "Douyin",
                        "video_id": "1234567890" if fmt == "long" else "9876543210",
                        "sha256": source_hash,
                        "file_size_bytes": source_file.stat().st_size,
                        "local_path": str(source_file),
                        "production_use_approved": True,
                    },
                }), encoding="utf-8")
            result = control_tower._inspect_release_outputs(tmp, time.time() - 1)
        self.assertEqual(result["status"], "ready_for_human_release_review")
        self.assertEqual(set(result["formats"]), {"long", "short"})


    def test_release_ready_rejects_source_file_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            production = Path(tmp) / "production"
            production.mkdir()
            for fmt, video_id in (("long", "1234567890"), ("short", "9876543210")):
                preview = production / f"{fmt}.mp4"
                preview.write_bytes(b"rendered-" + fmt.encode())
                _write_matching_qc(preview)
                source_file = production / f"{fmt}-source.mp4"
                source_file.write_bytes(b"actual-source-" + fmt.encode())
                (production / f"idea-01-{fmt}-manifest.json").write_text(json.dumps({
                    "render_status": "original_source_video_edited_with_vietnamese_voice",
                    "script_sha256": "c" * 64,
                    "voice_file": str(preview.with_suffix(".voice.wav")),
                    "voice_size_bytes": len(b"voice-fixture"),
                    "voice_sha256": hashlib.sha256(b"voice-fixture").hexdigest(),
                    "subtitle_sidecar": str(preview.with_suffix(".srt")),
                    "subtitle_size_bytes": preview.with_suffix(".srt").stat().st_size,
                    "subtitle_sha256": hashlib.sha256(preview.with_suffix(".srt").read_bytes()).hexdigest(),
                    "preview_file": str(preview),
                    "source_video_metadata": {
                        "platform": "Douyin",
                        "video_id": video_id,
                        "sha256": "f" * 64,
                        "file_size_bytes": source_file.stat().st_size,
                        "local_path": str(source_file),
                        "production_use_approved": True,
                    },
                }), encoding="utf-8")
            result = control_tower._inspect_release_outputs(tmp, time.time() - 1)
        self.assertEqual(result["status"], "blocked_no_verified_long_short_pair")
        self.assertTrue(any("SHA-256" in error for error in result["errors"]))

    def test_release_ready_rejects_failed_technical_qc(self):
        with tempfile.TemporaryDirectory() as tmp:
            production = Path(tmp) / "production"
            production.mkdir()
            for fmt in ("long", "short"):
                preview = production / f"{fmt}.mp4"
                preview.write_bytes(b"valid-test-media")
                _write_matching_qc(preview, passed=(fmt == "long"))
                (production / f"idea-01-{fmt}-manifest.json").write_text(json.dumps({
                    "render_status": "original_source_video_edited_with_vietnamese_voice",
                    "script_sha256": "c" * 64,
                    "voice_file": str(preview.with_suffix(".voice.wav")),
                    "voice_size_bytes": len(b"voice-fixture"),
                    "voice_sha256": hashlib.sha256(b"voice-fixture").hexdigest(),
                    "subtitle_sidecar": str(preview.with_suffix(".srt")),
                    "subtitle_size_bytes": preview.with_suffix(".srt").stat().st_size,
                    "subtitle_sha256": hashlib.sha256(preview.with_suffix(".srt").read_bytes()).hexdigest(),
                    "preview_file": str(preview),
                    "source_video_metadata": {
                        "platform": "Douyin",
                        "video_id": "1234567890" if fmt == "long" else "9876543210",
                        "sha256": ("a" if fmt == "long" else "b") * 64,
                        "production_use_approved": True,
                    },
                }), encoding="utf-8")
            result = control_tower._inspect_release_outputs(tmp, time.time() - 1)
        self.assertEqual(result["status"], "blocked_no_verified_long_short_pair")


    def test_release_ready_rejects_stale_mp4_even_when_manifest_and_qc_are_new(self):
        with tempfile.TemporaryDirectory() as tmp:
            production = Path(tmp) / "production"
            production.mkdir()
            for fmt in ("long", "short"):
                preview = production / f"{fmt}.mp4"
                preview.write_bytes(b"stale-media")
                old = time.time() - 100
                import os
                os.utime(preview, (old, old))
                _write_matching_qc(preview)
                (production / f"idea-01-{fmt}-manifest.json").write_text(json.dumps({
                    "render_status": "original_source_video_edited_with_vietnamese_voice",
                    "script_sha256": "c" * 64,
                    "voice_file": str(preview.with_suffix(".voice.wav")),
                    "voice_size_bytes": len(b"voice-fixture"),
                    "voice_sha256": hashlib.sha256(b"voice-fixture").hexdigest(),
                    "subtitle_sidecar": str(preview.with_suffix(".srt")),
                    "subtitle_size_bytes": preview.with_suffix(".srt").stat().st_size,
                    "subtitle_sha256": hashlib.sha256(preview.with_suffix(".srt").read_bytes()).hexdigest(),
                    "preview_file": str(preview),
                    "source_video_metadata": {
                        "platform": "Douyin",
                        "video_id": "1234567890" if fmt == "long" else "9876543210",
                        "sha256": ("a" if fmt == "long" else "b") * 64,
                        "production_use_approved": True,
                    },
                }), encoding="utf-8")
            result = control_tower._inspect_release_outputs(tmp, time.time() - 1)
        self.assertEqual(result["status"], "blocked_no_verified_long_short_pair")

    def test_release_ready_rejects_both_formats_pointing_to_same_mp4(self):
        with tempfile.TemporaryDirectory() as tmp:
            production = Path(tmp) / "production"
            production.mkdir()
            preview = production / "shared.mp4"
            preview.write_bytes(b"shared-media")
            _write_matching_qc(preview)
            for fmt in ("long", "short"):
                (production / f"idea-01-{fmt}-manifest.json").write_text(json.dumps({
                    "render_status": "original_source_video_edited_with_vietnamese_voice",
                    "script_sha256": "c" * 64,
                    "voice_file": str(preview.with_suffix(".voice.wav")),
                    "voice_size_bytes": len(b"voice-fixture"),
                    "voice_sha256": hashlib.sha256(b"voice-fixture").hexdigest(),
                    "subtitle_sidecar": str(preview.with_suffix(".srt")),
                    "subtitle_size_bytes": preview.with_suffix(".srt").stat().st_size,
                    "subtitle_sha256": hashlib.sha256(preview.with_suffix(".srt").read_bytes()).hexdigest(),
                    "preview_file": str(preview),
                    "source_video_metadata": {
                        "platform": "Douyin",
                        "video_id": "1234567890" if fmt == "long" else "9876543210",
                        "sha256": ("a" if fmt == "long" else "b") * 64,
                        "production_use_approved": True,
                    },
                }), encoding="utf-8")
            result = control_tower._inspect_release_outputs(tmp, time.time() - 1)
        self.assertEqual(result["status"], "blocked_no_verified_long_short_pair")

    def test_release_ready_rejects_same_douyin_source_for_both_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            production = Path(tmp) / "production"
            production.mkdir()
            for fmt in ("long", "short"):
                preview = production / f"{fmt}.mp4"
                preview.write_bytes(b"valid-test-media")
                _write_matching_qc(preview)
                (production / f"idea-01-{fmt}-manifest.json").write_text(json.dumps({
                    "render_status": "original_source_video_edited_with_vietnamese_voice",
                    "script_sha256": "c" * 64,
                    "voice_file": str(preview.with_suffix(".voice.wav")),
                    "voice_size_bytes": len(b"voice-fixture"),
                    "voice_sha256": hashlib.sha256(b"voice-fixture").hexdigest(),
                    "subtitle_sidecar": str(preview.with_suffix(".srt")),
                    "subtitle_size_bytes": preview.with_suffix(".srt").stat().st_size,
                    "subtitle_sha256": hashlib.sha256(preview.with_suffix(".srt").read_bytes()).hexdigest(),
                    "preview_file": str(preview),
                    "source_video_metadata": {
                        "platform": "Douyin",
                        "video_id": "1234567890",
                        "sha256": "a" * 64,
                        "production_use_approved": True,
                    },
                }), encoding="utf-8")
            result = control_tower._inspect_release_outputs(tmp, time.time() - 1)
        self.assertEqual(result["status"], "blocked_no_verified_long_short_pair")


    def test_release_ready_rejects_mp4_changed_after_qc(self):
        with tempfile.TemporaryDirectory() as tmp:
            production = Path(tmp) / "production"
            production.mkdir()
            for fmt, video_id in (("long", "1234567890"), ("short", "9876543210")):
                preview = production / f"{fmt}.mp4"
                preview.write_bytes(b"rendered-" + fmt.encode())
                _write_matching_qc(preview)
                source_file = production / f"{fmt}-source.mp4"
                source_file.write_bytes(b"source-" + fmt.encode())
                source_hash = hashlib.sha256(source_file.read_bytes()).hexdigest()
                (production / f"idea-01-{fmt}-manifest.json").write_text(json.dumps({
                    "render_status": "original_source_video_edited_with_vietnamese_voice",
                    "script_sha256": "c" * 64,
                    "voice_file": str(preview.with_suffix(".voice.wav")),
                    "voice_size_bytes": len(b"voice-fixture"),
                    "voice_sha256": hashlib.sha256(b"voice-fixture").hexdigest(),
                    "subtitle_sidecar": str(preview.with_suffix(".srt")),
                    "subtitle_size_bytes": preview.with_suffix(".srt").stat().st_size,
                    "subtitle_sha256": hashlib.sha256(preview.with_suffix(".srt").read_bytes()).hexdigest(),
                    "preview_file": str(preview),
                    "source_video_metadata": {"platform": "Douyin", "video_id": video_id,
                        "sha256": source_hash, "file_size_bytes": source_file.stat().st_size,
                        "local_path": str(source_file), "production_use_approved": True},
                }), encoding="utf-8")
            (production / "long.mp4").write_bytes(b"tampered-after-qc")
            result = control_tower._inspect_release_outputs(tmp, time.time() - 1)
        self.assertEqual(result["status"], "blocked_no_verified_long_short_pair")
        self.assertTrue(any("QC report" in error for error in result["errors"]))

    def test_release_ready_rejects_qc_claim_with_wrong_dimensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            production = Path(tmp) / "production"
            production.mkdir()
            for fmt, video_id in (("long", "1234567890"), ("short", "9876543210")):
                preview = production / f"{fmt}.mp4"
                preview.write_bytes(b"rendered-" + fmt.encode())
                _write_matching_qc(preview)
                qc_path = preview.with_suffix(".qc.json")
                qc = json.loads(qc_path.read_text(encoding="utf-8"))
                if fmt == "short":
                    qc["width"], qc["height"] = 720, 1280
                qc_path.write_text(json.dumps(qc), encoding="utf-8")
                source_file = production / f"{fmt}-source.mp4"
                source_file.write_bytes(b"source-" + fmt.encode())
                source_hash = hashlib.sha256(source_file.read_bytes()).hexdigest()
                (production / f"idea-01-{fmt}-manifest.json").write_text(json.dumps({
                    "render_status": "original_source_video_edited_with_vietnamese_voice",
                    "script_sha256": "c" * 64,
                    "voice_file": str(preview.with_suffix(".voice.wav")),
                    "voice_size_bytes": len(b"voice-fixture"),
                    "voice_sha256": hashlib.sha256(b"voice-fixture").hexdigest(),
                    "subtitle_sidecar": str(preview.with_suffix(".srt")),
                    "subtitle_size_bytes": preview.with_suffix(".srt").stat().st_size,
                    "subtitle_sha256": hashlib.sha256(preview.with_suffix(".srt").read_bytes()).hexdigest(),
                    "preview_file": str(preview),
                    "source_video_metadata": {"platform": "Douyin", "video_id": video_id,
                        "sha256": source_hash, "file_size_bytes": source_file.stat().st_size,
                        "local_path": str(source_file), "production_use_approved": True},
                }), encoding="utf-8")
            result = control_tower._inspect_release_outputs(tmp, time.time() - 1)
        self.assertEqual(result["status"], "blocked_no_verified_long_short_pair")
        self.assertTrue(any("báo cáo QC" in error for error in result["errors"]))

    def test_release_ready_rejects_voice_or_subtitle_changed_after_manifest(self):
        for artifact_kind in ("voice", "subtitle"):
            with self.subTest(artifact_kind=artifact_kind), tempfile.TemporaryDirectory() as tmp:
                production = Path(tmp) / "production"
                production.mkdir()
                for fmt, video_id in (("long", "1234567890"), ("short", "9876543210")):
                    preview = production / f"{fmt}.mp4"
                    preview.write_bytes(b"rendered-" + fmt.encode())
                    _write_matching_qc(preview)
                    source_file = production / f"{fmt}-source.mp4"
                    source_file.write_bytes(b"source-" + fmt.encode())
                    voice = preview.with_suffix(".voice.wav")
                    subtitle = preview.with_suffix(".srt")
                    (production / f"idea-01-{fmt}-manifest.json").write_text(json.dumps({
                        "render_status": "original_source_video_edited_with_vietnamese_voice",
                    "script_sha256": "c" * 64,
                        "preview_file": str(preview),
                        "voice_file": str(voice),
                        "voice_size_bytes": voice.stat().st_size,
                        "voice_sha256": hashlib.sha256(voice.read_bytes()).hexdigest(),
                        "subtitle_sidecar": str(subtitle),
                        "subtitle_size_bytes": subtitle.stat().st_size,
                        "subtitle_sha256": hashlib.sha256(subtitle.read_bytes()).hexdigest(),
                        "source_video_metadata": {
                            "platform": "Douyin", "video_id": video_id,
                            "sha256": hashlib.sha256(source_file.read_bytes()).hexdigest(),
                            "file_size_bytes": source_file.stat().st_size,
                            "local_path": str(source_file), "production_use_approved": True,
                        },
                    }), encoding="utf-8")
                changed = production / ("long.voice.wav" if artifact_kind == "voice" else "long.srt")
                changed.write_bytes(b"tampered-artifact")
                result = control_tower._inspect_release_outputs(tmp, time.time() - 1)
                self.assertEqual(result["status"], "blocked_no_verified_long_short_pair")
                self.assertTrue(any(artifact_kind in error for error in result["errors"]))

    def test_release_ready_rejects_long_short_from_different_script_packages(self):
        with tempfile.TemporaryDirectory() as tmp:
            production = Path(tmp) / "production"
            production.mkdir()
            for fmt, video_id, digest in (
                ("long", "1234567890", "a" * 64),
                ("short", "9876543210", "b" * 64),
            ):
                preview = production / f"{fmt}.mp4"
                preview.write_bytes(b"rendered-" + fmt.encode())
                _write_matching_qc(preview)
                source_file = production / f"{fmt}-source.mp4"
                source_file.write_bytes(b"source-" + fmt.encode())
                (production / f"idea-01-{fmt}-manifest.json").write_text(json.dumps({
                    "render_status": "original_source_video_edited_with_vietnamese_voice",
                    "script_sha256": digest,
                    "preview_file": str(preview),
                    "voice_file": str(preview.with_suffix(".voice.wav")),
                    "voice_size_bytes": preview.with_suffix(".voice.wav").stat().st_size,
                    "voice_sha256": hashlib.sha256(preview.with_suffix(".voice.wav").read_bytes()).hexdigest(),
                    "subtitle_sidecar": str(preview.with_suffix(".srt")),
                    "subtitle_size_bytes": preview.with_suffix(".srt").stat().st_size,
                    "subtitle_sha256": hashlib.sha256(preview.with_suffix(".srt").read_bytes()).hexdigest(),
                    "source_video_metadata": {
                        "platform": "Douyin", "video_id": video_id,
                        "sha256": hashlib.sha256(source_file.read_bytes()).hexdigest(),
                        "file_size_bytes": source_file.stat().st_size,
                        "local_path": str(source_file), "production_use_approved": True,
                    },
                }), encoding="utf-8")
            result = control_tower._inspect_release_outputs(tmp, time.time() - 1)
        self.assertEqual(result["status"], "blocked_no_verified_long_short_pair")
        self.assertTrue(any("kịch bản" in error for error in result["errors"]))

    def test_public_admin_auth_requires_exact_bearer_token(self):
        from unittest.mock import patch

        with patch.object(control_tower, "ADMIN_TOKEN", "test-secret"):
            self.assertTrue(control_tower._authorized_admin({"Authorization": "Bearer test-secret"}))
            self.assertFalse(control_tower._authorized_admin({"Authorization": "Bearer wrong"}))
            self.assertFalse(control_tower._authorized_admin({}))
        with patch.object(control_tower, "ADMIN_TOKEN", ""):
            self.assertFalse(control_tower._authorized_admin({"Authorization": "Bearer test-secret"}))

    def test_public_admin_origin_guard_requires_assigned_https_host(self):
        from unittest.mock import patch

        with patch.object(control_tower, "PUBLIC_READ_ONLY", True), patch.object(
            control_tower, "PUBLIC_HOSTNAME", "bqi.example.onrender.com"
        ):
            self.assertTrue(control_tower._request_is_local({
                "Host": "bqi.example.onrender.com",
                "Origin": "https://bqi.example.onrender.com",
            }, require_origin=True))
            self.assertFalse(control_tower._request_is_local({
                "Host": "bqi.example.onrender.com",
                "Origin": "https://attacker.example",
            }, require_origin=True))
            self.assertFalse(control_tower._request_is_local({
                "Host": "bqi.example.onrender.com",
            }, require_origin=True))
            self.assertFalse(control_tower._request_is_local({
                "Host": "attacker.example",
                "Origin": "https://bqi.example.onrender.com",
            }, require_origin=True))

    def test_public_dashboard_contains_admin_unlock_controls(self):
        self.assertIn('id="adminKey"', control_tower._PAGE)
        self.assertIn('function unlockAdmin()', control_tower._PAGE)
        self.assertIn('Authorization', control_tower._PAGE)

    def test_admin_authorization_requires_configured_constant_time_bearer_token(self):
        from unittest.mock import patch

        with patch.object(control_tower, "ADMIN_TOKEN", "test-admin-secret"):
            self.assertTrue(control_tower._authorized_admin({"Authorization": "Bearer test-admin-secret"}))
            self.assertFalse(control_tower._authorized_admin({"Authorization": "Bearer wrong"}))
            self.assertFalse(control_tower._authorized_admin({}))
        with patch.object(control_tower, "ADMIN_TOKEN", ""):
            self.assertFalse(control_tower._authorized_admin({"Authorization": "Bearer anything"}))

    def test_public_snapshot_redacts_paths_errors_and_event_logs(self):
        with control_tower._LOCK:
            control_tower._STATE.update(
                status="failed",
                error="Traceback at /srv/private/token.json",
                last_result={
                    "pipeline_execution": "completed",
                    "accepted_count": 2,
                    "source_evidence_count": 2,
                    "json_report": "/srv/private/report.json",
                    "production": {"status": "blocked", "formats": {"long": {"preview_file": "/srv/private/video.mp4"}}},
                    "release_audit": {
                        "status": "blocked",
                        "publish_private_ready": False,
                        "publish_public_ready": False,
                        "reasons": ["/srv/private/secret.json"],
                    },
                },
            )
            control_tower._EVENTS[:] = [{"time": "12:00:00", "level": "error", "message": "secret /srv/private/token"}]
        public = control_tower._public_snapshot()
        serialized = json.dumps(public)
        self.assertTrue(public["read_only"])
        self.assertEqual(public["error"], "Có lỗi trong lần chạy gần nhất.")
        self.assertEqual(public["last_result"]["production"]["status"], "blocked")
        self.assertEqual(public["last_result"]["release_audit"]["reasons"], [])
        self.assertEqual(public["events"], [])
        self.assertNotIn("/srv/private", serialized)
        self.assertNotIn("token.json", serialized)

if __name__ == "__main__":
    unittest.main()
