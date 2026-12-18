from __future__ import annotations

"""Local BQI.P11 control tower for the existing production pipeline.

The dashboard reports observed pipeline output. It never fabricates source,
render, QC, or upload success and binds only to localhost by default.
"""
import hashlib
import hmac
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

_LOCK = threading.RLock()
_STATE = {
    "status": "idle", "progress": 0, "phase": "Standby",
    "started_at": None, "finished_at": None, "publishing": "not_started",
    "last_result": None, "error": None, "agents": [], "workers": {},
}
_EVENTS: list[dict] = []
_MAX_EVENTS = 250
_PHASES = [
    ("trend", "Trend intelligence", 10),
    ("research", "Content research", 20),
    ("source", "Douyin source validation", 30),
    ("download", "Authorized media intake", 40),
    ("translat", "Vietnamese adaptation", 50),
    ("tts", "Vietnamese narration", 60),
    ("render", "Video editing and render", 70),
    ("qc", "Quality assurance", 80),
    ("upload", "YouTube publishing", 90),
]
_AGENTS = [
    {"name": "ORCHESTRATOR", "role": "Phân công và điều phối", "state": "standby"},
    {"name": "TREND SCANNER", "role": "Nghiên cứu xu hướng Douyin", "state": "standby"},
    {"name": "SOURCE AUDITOR", "role": "Kiểm tra nguồn và căn cứ quyền sử dụng", "state": "standby"},
    {"name": "CONTENT ANALYST", "role": "Phân tích nội dung và lời thoại", "state": "standby"},
    {"name": "VIETNAMESE VOICE", "role": "Thuyết minh tiếng Việt", "state": "standby"},
    {"name": "VIDEO ENGINEER", "role": "Dựng video và xử lý âm thanh", "state": "standby"},
    {"name": "QUALITY CONTROL", "role": "Kiểm thử và kiểm soát chất lượng", "state": "standby"},
    {"name": "YOUTUBE OPS", "role": "Đăng tải và theo dõi kênh", "state": "standby"},
]

def _event(message: str, level: str = "info") -> None:
    item = {"time": time.strftime("%H:%M:%S"), "level": level, "message": message}
    with _LOCK:
        _EVENTS.append(item)
        del _EVENTS[:-_MAX_EVENTS]

def _snapshot() -> dict:
    with _LOCK:
        return {**_STATE, "agents": [dict(a) for a in _AGENTS], "workers": {k: dict(v) for k, v in _STATE.get("workers", {}).items()}, "events": list(_EVENTS)}


def _public_snapshot() -> dict:
    """Expose only operational summaries; never leak paths, source URLs, logs or audit details."""
    state = _snapshot()
    result = state.get("last_result") or {}
    production = result.get("production") or {}
    audit = result.get("release_audit") or {}
    return {
        "read_only": True,
        "status": state.get("status", "idle"),
        "progress": int(state.get("progress", 0)),
        "phase": state.get("phase", "Standby"),
        "started_at": state.get("started_at"),
        "finished_at": state.get("finished_at"),
        "publishing": "not_published",
        "error": "Có lỗi trong lần chạy gần nhất." if state.get("error") else None,
        "agents": [{"name": a.get("name"), "role": a.get("role"), "state": a.get("state")} for a in state.get("agents", [])],
        "workers": {k: {"task_id": v.get("task_id"), "status": v.get("status"), "attempts": v.get("attempts"), "updated_at": v.get("updated_at")} for k, v in state.get("workers", {}).items()},
        "events": [],
        "last_result": {
            "pipeline_execution": result.get("pipeline_execution"),
            "accepted_count": result.get("accepted_count"),
            "source_evidence_count": result.get("source_evidence_count"),
            "production": {"status": production.get("status")},
            "release_audit": {
                "status": audit.get("status"),
                "publish_private_ready": bool(audit.get("publish_private_ready")),
                "publish_public_ready": bool(audit.get("publish_public_ready")),
                "reasons": [],
            },
        } if result else None,
    }

def _set_agent(name: str, state: str) -> None:
    with _LOCK:
        for agent in _AGENTS:
            if agent["name"] == name:
                agent["state"] = state

def _report_worker(record) -> None:
    """Publish actual worker state and map active stages to their responsible lanes."""
    task_id = str(getattr(record, "task_id", "unknown"))
    state = str(getattr(record, "status", "unknown"))
    payload = {"task_id": task_id, "status": state, "attempts": int(getattr(record, "attempts", 0)), "error": getattr(record, "error", None), "updated_at": time.strftime("%H:%M:%S")}
    stage_agents = {
        "download": "SOURCE AUDITOR",
        "voice": "VIETNAMESE VOICE",
        "render": "VIDEO ENGINEER",
        "qc_manifest": "QUALITY CONTROL",
    }
    with _LOCK:
        _STATE.setdefault("workers", {})[task_id] = payload
        active_agents = {
            agent_name
            for worker_id, worker in _STATE["workers"].items()
            if worker.get("status") in {"running", "retrying"}
            for suffix, agent_name in stage_agents.items()
            if worker_id.endswith(f"_{suffix}")
        }
        for agent in _AGENTS:
            if agent["name"] in stage_agents.values():
                agent["state"] = "active" if agent["name"] in active_agents else "standby"
    level = "error" if state == "failed" else ("success" if state == "succeeded" else "info")
    _event(f"Worker {task_id}: {state} (attempt {payload['attempts']})", level)

def _observe(line: str) -> None:
    text = line.strip()
    if not text:
        return
    _event(text[:500])
    lowered = text.lower()
    matched = None
    for token, label, progress in _PHASES:
        if token in lowered:
            matched = (label, progress)
    if matched:
        with _LOCK:
            if _STATE["status"] == "running":
                _STATE["phase"] = matched[0]
                _STATE["progress"] = max(_STATE["progress"], matched[1])
        mapping = {
            "Trend intelligence": "TREND SCANNER",
            "Content research": "CONTENT ANALYST",
            "Douyin source validation": "SOURCE AUDITOR",
            "Authorized media intake": "SOURCE AUDITOR",
            "Vietnamese adaptation": "CONTENT ANALYST",
            "Vietnamese narration": "VIETNAMESE VOICE",
            "Video editing and render": "VIDEO ENGINEER",
            "Quality assurance": "QUALITY CONTROL",
            "YouTube publishing": "YOUTUBE OPS",
        }
        for name in _AGENTS:
            _set_agent(name["name"], "active" if name["name"] == mapping[matched[0]] else "standby")

class _LogWriter:
    def write(self, value: str) -> int:
        for line in value.splitlines():
            _observe(line)
        return len(value)
    def flush(self) -> None:
        pass

def _inspect_release_outputs(output_dir, run_started_epoch: float) -> dict:
    """Accept production readiness only when fresh long + short MP4s pass saved technical QC."""
    from pathlib import Path
    root = Path(output_dir) / "production"
    formats = {}
    errors = []
    long_manifests = sorted(root.glob("idea-*-long-manifest.json")) if root.is_dir() else []
    for long_path in reversed(long_manifests):
        if long_path.stat().st_mtime < run_started_epoch:
            continue
        short_path = long_path.with_name(long_path.name.replace("-long-manifest.json", "-short-manifest.json"))
        if not short_path.is_file() or short_path.stat().st_mtime < run_started_epoch:
            continue
        candidate = {}
        valid_pair = True
        for label, manifest_path in (("long", long_path), ("short", short_path)):
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                preview = Path(str(manifest.get("preview_file") or ""))
                qc_path = preview.with_suffix(".qc.json")
                if (manifest.get("render_status") != "original_source_video_edited_with_vietnamese_voice"
                        or not preview.is_file() or preview.stat().st_size == 0
                        or preview.stat().st_mtime < run_started_epoch
                        or not qc_path.is_file() or qc_path.stat().st_mtime < run_started_epoch):
                    raise ValueError(f"{label}: thiếu MP4/QC mới của lần chạy hiện tại hoặc trạng thái render không hợp lệ")
                qc = json.loads(qc_path.read_text(encoding="utf-8"))
                expected_dimensions = (1080, 1920) if label == "short" else (1920, 1080)
                qc_checks = qc.get("checks")
                if (qc.get("passed_preview_technical_qc") is not True
                        or qc.get("format") != label
                        or (qc.get("width"), qc.get("height")) != expected_dimensions
                        or qc.get("video_codec") != "h264"
                        or qc.get("audio_codec") != "aac"
                        or qc.get("subtitle_codec") != "mov_text"
                        or not isinstance(qc_checks, dict)
                        or not all(qc_checks.get(key) is True for key in (
                            "has_video", "orientation_matches", "resolution_at_least_720p",
                            "resolution_matches_render_target", "duration_positive", "has_audio",
                            "audio_duration_matches_video", "has_embedded_subtitles",
                            "subtitle_duration_matches_video", "h264_video"
                        ))):
                    raise ValueError(f"{label}: báo cáo QC thiếu kiểm tra bắt buộc hoặc sai định dạng/codec/độ phân giải.")
                preview_resolved = preview.resolve()
                preview_digest = hashlib.sha256()
                with preview_resolved.open("rb") as preview_stream:
                    for chunk in iter(lambda: preview_stream.read(1024 * 1024), b""):
                        preview_digest.update(chunk)
                if (str(qc.get("file") or "") != str(preview_resolved)
                        or qc.get("file_size_bytes") != preview_resolved.stat().st_size
                        or str(qc.get("sha256") or "").casefold() != preview_digest.hexdigest()):
                    raise ValueError(f"{label}: QC report không khớp đúng MP4 hiện tại (path/size/SHA-256).")
                # The release must be bound to the exact narration WAV and subtitle sidecar
                # used for this render; paths alone are not sufficient evidence.
                for artifact_name, size_key, hash_key in (
                    ("voice_file", "voice_size_bytes", "voice_sha256"),
                    ("subtitle_sidecar", "subtitle_size_bytes", "subtitle_sha256"),
                ):
                    artifact = Path(str(manifest.get(artifact_name) or ""))
                    if (not artifact.is_file() or artifact.stat().st_size <= 0
                            or artifact.stat().st_mtime < run_started_epoch):
                        raise ValueError(f"{label}: thiếu tệp {artifact_name} mới, rỗng hoặc không thuộc lần chạy hiện tại.")
                    artifact_digest = hashlib.sha256()
                    with artifact.open("rb") as artifact_stream:
                        for chunk in iter(lambda: artifact_stream.read(1024 * 1024), b""):
                            artifact_digest.update(chunk)
                    if (manifest.get(size_key) != artifact.stat().st_size
                            or str(manifest.get(hash_key) or "").casefold() != artifact_digest.hexdigest()):
                        raise ValueError(f"{label}: {artifact_name} không khớp dung lượng/SHA-256 trong manifest.")
                script_digest = str(manifest.get("script_sha256") or "").strip().casefold()
                if not re.fullmatch(r"[a-f0-9]{64}", script_digest):
                    raise ValueError(f"{label}: thiếu SHA-256 hợp lệ của bộ kịch bản đã duyệt.")
                source_meta = manifest.get("source_video_metadata")
                if not isinstance(source_meta, dict):
                    raise ValueError(f"{label}: thiếu metadata định danh video nguồn Douyin.")
                source_id = str(source_meta.get("video_id") or "").strip()
                source_hash = str(source_meta.get("sha256") or "").strip().casefold()
                source_file = Path(str(source_meta.get("local_path") or ""))
                if (str(source_meta.get("platform") or "").strip().casefold() != "douyin"
                        or not re.fullmatch(r"\d{8,30}", source_id)
                        or not re.fullmatch(r"[a-f0-9]{64}", source_hash)
                        or source_meta.get("production_use_approved") is not True):
                    raise ValueError(f"{label}: nguồn không có ID/hash Douyin hợp lệ hoặc chưa được duyệt sử dụng.")
                if not source_file.is_file() or source_file.stat().st_size <= 0:
                    raise ValueError(f"{label}: không tìm thấy tệp Douyin nguồn thực tế.")
                source_size = source_meta.get("file_size_bytes")
                if source_size is not None:
                    try:
                        recorded_size = int(source_size)
                    except (TypeError, ValueError) as exc:
                        raise ValueError(f"{label}: metadata dung lượng tệp nguồn không hợp lệ.") from exc
                    if recorded_size != source_file.stat().st_size:
                        raise ValueError(f"{label}: dung lượng tệp nguồn không khớp metadata.")
                digest = hashlib.sha256()
                with source_file.open("rb") as source_stream:
                    for chunk in iter(lambda: source_stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                if digest.hexdigest() != source_hash:
                    raise ValueError(f"{label}: SHA-256 tệp nguồn thực tế không khớp metadata.")
                candidate[label] = {
                    "preview_file": str(preview),
                    "technical_qc": "passed",
                    "manifest": str(manifest_path),
                    "source_video_id": source_id,
                    "source_sha256": source_hash,
                    "script_sha256": script_digest,
                }
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                errors.append(f"{label}: {type(exc).__name__}: {exc}")
                valid_pair = False
                break
        if valid_pair:
            long_preview = candidate["long"]["preview_file"]
            short_preview = candidate["short"]["preview_file"]
            if long_preview == short_preview:
                errors.append("long/short: hai manifest trỏ cùng một tệp MP4; cặp đầu ra không độc lập.")
                continue
            if candidate["long"]["script_sha256"] != candidate["short"]["script_sha256"]:
                errors.append("long/short: hai manifest không cùng bộ kịch bản đã duyệt.")
                continue
            if (candidate["long"]["source_video_id"] == candidate["short"]["source_video_id"]
                    or candidate["long"]["source_sha256"] == candidate["short"]["source_sha256"]):
                errors.append("long/short: hai đầu ra không dùng hai video Douyin nguồn độc lập.")
                continue
            return {"status": "ready_for_human_release_review", "formats": candidate, "errors": []}
    return {
        "status": "blocked_no_verified_long_short_pair",
        "formats": formats,
        "errors": errors,
        "notice": "Pipeline execution alone is not proof that two fresh MP4s passed technical QC.",
    }



def _run_release_audit(plan_path) -> dict:
    """Run the independent script/source/voice/OAuth release gate and persist its report."""
    from pathlib import Path
    from scripts.release_audit import build_release_audit, write_report

    config_path = Path(__file__).resolve().parents[1] / "config.json"
    report = build_release_audit(plan_path, config_path=config_path)
    json_report, markdown_report = write_report(report, output_dir=Path(plan_path).parent)
    return {
        **report,
        "json_report": str(json_report),
        "markdown_report": str(markdown_report),
    }


def _run_pipeline() -> None:
    run_started_epoch = time.time()
    with _LOCK:
        _STATE.update(status="running", progress=1, phase="Initializing pipeline",
                      started_at=time.strftime("%Y-%m-%d %H:%M:%S"), finished_at=None,
                      publishing="not_published", last_result=None, error=None, workers={})
        for agent in _AGENTS:
            agent["state"] = "active" if agent["name"] == "ORCHESTRATOR" else "standby"
    _event("Pipeline started. Progress is derived from observed output, not simulated.")
    try:
        from contextlib import redirect_stdout, redirect_stderr
        from .config import load_config
        from .pipeline import run_pipeline
        writer = _LogWriter()
        with redirect_stdout(writer), redirect_stderr(writer):
            plan, json_path, md_path = run_pipeline(load_config())
        # This pipeline builds a plan and may prepare local media. It does not
        # call the YouTube upload API, so configuration alone must never imply
        # that a public upload is enabled or completed.
        release = _inspect_release_outputs(json_path.parent, run_started_epoch)
        try:
            release_audit = _run_release_audit(json_path)
        except Exception as audit_exc:
            release_audit = {
                "status": "audit_error",
                "publish_private_ready": False,
                "publish_public_ready": False,
                "reasons": [f"{type(audit_exc).__name__}: {audit_exc}"],
            }
            _event(f"Release audit could not complete: {type(audit_exc).__name__}: {audit_exc}", "error")
        production_ready = release["status"] == "ready_for_human_release_review"
        with _LOCK:
            _STATE.update(
                status="completed" if production_ready else "blocked",
                progress=100,
                phase="Long + Short previews passed technical QC" if production_ready else "Production blocked / awaiting valid source or QC",
                finished_at=time.strftime("%Y-%m-%d %H:%M:%S"),
                publishing="not_published",
                last_result={"pipeline_execution": "completed",
                             "production": release,
                             "release_audit": release_audit,
                             "collected_count": plan.get("collected_count"),
                             "accepted_count": plan.get("accepted_count"),
                             "source_evidence_count": plan.get("source_evidence_count", 0),
                             "json_report": str(json_path), "markdown_report": str(md_path)},
            )
        if production_ready:
            _event("A fresh long + Short MP4 pair passed saved technical QC. Human release review is still required.", "success")
        else:
            _event("Pipeline code finished, but no fresh long + Short MP4 pair passed technical QC. Production remains blocked.", "warning")
        _event(
            f"Release audit: {release_audit.get('status', 'unknown')}; "
            f"private_ready={bool(release_audit.get('publish_private_ready'))}; "
            f"public_ready={bool(release_audit.get('publish_public_ready'))}.",
            "success" if release_audit.get("publish_private_ready") else "warning",
        )
        _event("This pipeline run does not perform a YouTube upload. No public upload is claimed.", "warning")
    except Exception as exc:
        with _LOCK:
            _STATE.update(status="failed", phase="Pipeline error",
                          finished_at=time.strftime("%Y-%m-%d %H:%M:%S"),
                          error=f"{type(exc).__name__}: {exc}")
        _event(f"Pipeline failed: {type(exc).__name__}: {exc}", "error")
    finally:
        for agent in _AGENTS:
            _set_agent(agent["name"], "standby")

_PAGE = r"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#070b12"><title>BQI.P11 — VIP Operations Center</title>
<style>
:root{color-scheme:dark;--bg:#070b12;--panel:#0d1420;--line:#1b2b40;--muted:#8293aa;--text:#e7eef8;--gold:#e8bd70;--cyan:#65d9e8;--green:#67e3ad;--red:#ff7185}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 12% -8%,#1b314b 0,transparent 38%),radial-gradient(ellipse at 95% 12%,#20223c 0,transparent 28%),var(--bg);color:var(--text);font:14px Inter,ui-sans-serif,system-ui,-apple-system,Segoe UI,sans-serif;min-height:100vh}
button{font:inherit;cursor:pointer}.shell{max-width:1600px;margin:auto;padding:0 30px 34px}.top{height:76px;border-bottom:1px solid #ffffff12;display:flex;align-items:center;justify-content:space-between;gap:20px}.brand{display:flex;align-items:center;gap:13px}.logo{width:39px;height:39px;border:1px solid #e8bd7080;border-radius:12px;display:grid;place-items:center;color:var(--gold);font-weight:900;letter-spacing:-2px;background:linear-gradient(145deg,#e8bd7020,#ffffff05);box-shadow:0 0 30px #e8bd7015}.brand strong{letter-spacing:2px;font-size:13px}.brand small,.eyebrow{display:block;color:var(--muted);font-size:10px;letter-spacing:1.7px;margin-top:4px}.topright{display:flex;align-items:center;gap:17px;color:var(--muted);font-size:12px}.online{color:var(--green)}.online:before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--green);margin-right:8px;box-shadow:0 0 12px var(--green)}
.hero{display:flex;justify-content:space-between;align-items:end;padding:32px 0 24px;gap:20px}.hero h1{font-size:clamp(25px,3vw,38px);letter-spacing:-1.3px;margin:8px 0 6px}.hero p{color:var(--muted);margin:0;max-width:700px;line-height:1.6}.hero-actions{display:flex;gap:10px;flex-wrap:wrap}.btn{border:1px solid #e8bd7080;background:linear-gradient(135deg,#e8bd7024,#e8bd7008);color:var(--gold);border-radius:9px;padding:12px 17px;font-weight:700}.btn.secondary{border-color:var(--line);background:#111c2b;color:#d5e1f0}.btn:disabled{opacity:.4;cursor:not-allowed}
.notice{display:flex;gap:12px;align-items:flex-start;padding:13px 16px;border:1px solid #e8bd7040;background:#e8bd700b;border-radius:10px;color:#d8c39d;line-height:1.5;margin-bottom:18px}.notice b{color:var(--gold)}
.grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:14px}.card{background:linear-gradient(145deg,#111c2bdb,#0c1420f2);border:1px solid var(--line);border-radius:14px;padding:18px;box-shadow:0 14px 35px #0003;min-width:0}.span3{grid-column:span 3}.span4{grid-column:span 4}.span5{grid-column:span 5}.span7{grid-column:span 7}.span8{grid-column:span 8}.span12{grid-column:span 12}.cardhead{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:14px}.cardhead h2{font-size:12px;letter-spacing:1.4px;text-transform:uppercase;margin:0}.tag{font-size:10px;color:var(--muted);border:1px solid var(--line);border-radius:20px;padding:5px 8px}.metric{font-size:30px;font-weight:750;letter-spacing:-1px;margin:4px 0;color:var(--text)}.sub{font-size:11px;color:var(--muted)}.gold{color:var(--gold)}.cyan{color:var(--cyan)}.green{color:var(--green)}.red{color:var(--red)}.bar{height:7px;background:#202c3b;border-radius:9px;overflow:hidden;margin:14px 0 9px}.bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,var(--gold),var(--cyan));border-radius:9px;transition:width .5s}.phase{font-size:12px;color:var(--cyan)}.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.kpi{padding:13px;border:1px solid #ffffff0c;border-radius:10px;background:#ffffff04}.kpi label{font-size:10px;color:var(--muted);letter-spacing:1px}.kpi strong{display:block;font-size:21px;margin-top:7px}
.lanes{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.lane{border:1px solid var(--line);background:#ffffff03;border-radius:11px;padding:13px;min-height:100px}.lane .num{font-size:10px;color:var(--gold);letter-spacing:1px}.lane b{display:block;font-size:12px;margin:8px 0 5px}.lane small{color:var(--muted);font-size:10px;line-height:1.4}.state{display:inline-flex;align-items:center;gap:6px;font-size:10px;color:var(--muted)}.state:before{content:"";width:6px;height:6px;border-radius:50%;background:#66768b}.state.active{color:var(--green)}.state.active:before{background:var(--green);box-shadow:0 0 9px var(--green)}.agentgrid{display:grid;grid-template-columns:repeat(2,1fr);gap:9px}.agent{display:flex;align-items:center;gap:10px;padding:11px;border:1px solid #ffffff10;border-radius:10px;background:#ffffff03}.avatar{width:31px;height:31px;border-radius:9px;background:#19283b;color:var(--cyan);display:grid;place-items:center;font-size:10px;font-weight:800}.agent b{display:block;font-size:11px}.agent small{display:block;color:var(--muted);font-size:10px;margin-top:4px}.agent .state{margin-left:auto}
.stream{height:300px;overflow:auto;background:#080e17;border:1px solid #1b2b40;border-radius:10px;padding:12px}.event{display:flex;gap:12px;padding:9px 2px;border-bottom:1px solid #ffffff0a;font-size:11px;line-height:1.5}.event time{color:#71849d;white-space:nowrap}.event .success{color:var(--green)}.event .warning{color:var(--gold)}.event .error{color:var(--red)}.event .info{color:#c5d1df}.detail{display:flex;justify-content:space-between;gap:12px;padding:10px 0;border-bottom:1px solid #ffffff0d;font-size:11px}.detail span{color:var(--muted)}.detail b{text-align:right;overflow-wrap:anywhere}.foot{color:#607188;text-align:center;padding:25px 0 0;font-size:10px;letter-spacing:1px}
@media(max-width:1000px){.span3,.span4,.span5,.span7,.span8{grid-column:span 6}.lanes{grid-template-columns:repeat(2,1fr)}}@media(max-width:650px){.shell{padding:0 14px 24px}.top{height:auto;padding:16px 0}.topright{font-size:10px}.hero{display:block;padding:25px 0 18px}.hero-actions{margin-top:18px}.span3,.span4,.span5,.span7,.span8,.span12{grid-column:span 12}.kpis{grid-template-columns:repeat(2,1fr)}.lanes{grid-template-columns:repeat(2,1fr)}.agentgrid{grid-template-columns:1fr}.card{padding:15px}}
</style></head><body><div class="shell">
<header class="top"><div class="brand"><div class="logo">BQ</div><div><strong>BQI.P11 <span class="gold">/</span> OPERATIONS</strong><small>AI MEDIA FACTORY • CONTROL CENTER</small></div></div><div class="topright"><span class="online" id="connection">LOCAL NODE ONLINE</span><span id="clock">--:--:--</span></div></header>
<section class="hero"><div><span class="eyebrow">AUTONOMOUS MEDIA INTELLIGENCE</span><h1>Command <span class="gold">Center.</span></h1><p>Điều hành quy trình nội dung Douyin → phân tích → Việt hóa → dựng video → kiểm định → YouTube trong một không gian vận hành thống nhất.</p></div><div class="hero-actions"><input id="adminKey" type="password" autocomplete="current-password" placeholder="Admin access key" aria-label="Admin access key" style="max-width:190px;min-width:130px;border:1px solid var(--line);background:#0b1421;color:var(--text);border-radius:9px;padding:11px"><button class="btn secondary" onclick="unlockAdmin()">Mở quyền điều khiển</button><button class="btn secondary" onclick="refresh()">↻ Làm mới</button><button class="btn" id="run" onclick="startRun()">▶ Khởi chạy pipeline</button></div></section>
<div class="notice"><span>◆</span><div><b>Chế độ vận hành hiện tại:</b> bảng điều khiển nhiều phòng ban đã sẵn sàng; các giai đoạn chuẩn bị nguồn vẫn theo thứ tự; hai nhánh sản xuất Long và Short hiện chạy song song trong workspace riêng. Các agent khác chưa được tách thành tiến trình độc lập. Trạng thái agent chỉ phản ánh hoạt động được backend ghi nhận. Không tự đăng YouTube.</div></div>
<main class="grid">
<section class="card span8"><div class="cardhead"><h2>Pipeline monitor</h2><span class="tag" id="status">IDLE</span></div><div class="kpis"><div class="kpi"><label>TIẾN ĐỘ</label><strong id="progress">0%</strong></div><div class="kpi"><label>TRẠNG THÁI</label><strong id="runstate" class="cyan">Standby</strong></div><div class="kpi"><label>PHÁT HÀNH</label><strong id="publishing" class="gold">Chưa đăng</strong></div><div class="kpi"><label>AGENT ĐANG CHẠY</label><strong id="activeCount">0 / 8</strong></div></div><div class="bar"><i id="bar"></i></div><div class="phase" id="phase">Đang chờ lệnh khởi chạy</div><div class="detail"><span>Bắt đầu</span><b id="started">—</b></div><div class="detail"><span>Kết thúc</span><b id="finished">—</b></div></section>
<section class="card span4"><div class="cardhead"><h2>Factory status</h2><span class="tag">SYSTEM</span></div><div class="metric gold">BQI<span class="cyan">.P11</span></div><div class="detail"><span>Nguồn nội dung</span><b>Douyin only</b></div><div class="detail"><span>Đầu ra mục tiêu</span><b>Long + Short</b></div><div class="detail"><span>QC kỹ thuật Long + Short</span><b id="qcStatus">Chưa kiểm tra</b></div><div class="detail"><span>Release Audit</span><b id="auditStatus">Chưa chạy</b></div><div class="detail"><span>Upload private</span><b id="privateReady">Chưa xác nhận</b></div><div class="detail"><span>Publish public</span><b id="publicReady">Đang khóa</b></div><div class="detail"><span>Điều kiện còn thiếu</span><b id="auditReasonCount">—</b></div><div id="auditReasons" class="sub" style="line-height:1.6;margin:8px 0 12px">Chưa có báo cáo kiểm tra.</div><div class="detail"><span>YouTube</span><b class="gold">Not published</b></div><div class="detail"><span>Execution mode</span><b>Parallel Long + Short tracks</b></div></section>
<section class="card span12"><div class="cardhead"><h2>Parallel department lanes</h2><span class="tag">8 FUNCTIONAL UNITS</span></div><div class="lanes" id="lanes"></div></section>
<section class="card span12"><div class="cardhead"><h2>Parallel worker execution</h2><span class="tag">OBSERVED TASK STATES</span></div><div id="workerGrid" class="agentgrid"><div class="sub">Chưa có worker nào được khởi chạy trong lần chạy này.</div></div></section>
<section class="card span7"><div class="cardhead"><h2>AI workforce</h2><span class="tag">LIVE BACKEND STATE</span></div><div class="agentgrid" id="agents"></div></section>
<section class="card span5"><div class="cardhead"><h2>Run diagnostics</h2><span class="tag">LATEST RESULT</span></div><div class="detail"><span>Pipeline execution</span><b id="execResult">—</b></div><div class="detail"><span>Accepted ideas</span><b id="accepted">—</b></div><div class="detail"><span>Source evidence</span><b id="sources">—</b></div><div class="detail"><span>Output package</span><b id="output">—</b></div><div class="detail"><span>Errors</span><b id="error" class="green">None</b></div></section>
<section class="card span12"><div class="cardhead"><h2>Live event stream</h2><span class="tag">OBSERVED LOGS</span></div><div class="stream" id="logs"><div class="event"><time>--:--:--</time><span class="info">Control Tower initialized. Waiting for backend.</span></div></div></section>
</main><footer class="foot">BQI.P11 • PUBLIC READ-ONLY OPERATIONS DASHBOARD • BUILD 2026.12</footer></div>
<script>
const laneNames=[["01","TREND INTELLIGENCE","Tìm chủ đề đang tăng trưởng"],["02","SOURCE AUDIT","Xác minh link và quyền sử dụng"],["03","CONTENT ANALYSIS","ASR, dịch và biên tập"],["04","VOICE STUDIO","Tạo giọng Việt / lồng tiếng"],["05","VIDEO ENGINE","Dựng Long + Short"],["06","QUALITY CONTROL","QC hình, tiếng, phụ đề"],["07","RELEASE GATE","Kiểm tra điều kiện phát hành"],["08","YOUTUBE OPS","Đăng tải theo phê duyệt"]];
function esc(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function adminHeaders(){const token=sessionStorage.getItem("bqi_admin_token")||"";return token?{"Authorization":"Bearer "+token}:{};}
function unlockAdmin(){const field=document.getElementById("adminKey");const token=field.value.trim();if(!token){alert("Nhập Admin access key để mở quyền điều khiển.");return;}sessionStorage.setItem("bqi_admin_token",token);field.value="";refresh();}
function renderLanes(agents){const byName=new Map(agents.map(a=>[a.name,a]));const map=["TREND SCANNER","SOURCE AUDITOR","CONTENT ANALYST","VIETNAMESE VOICE","VIDEO ENGINEER","QUALITY CONTROL","ORCHESTRATOR","YOUTUBE OPS"];document.getElementById("lanes").innerHTML=laneNames.map((l,i)=>{const a=byName.get(map[i]);const active=a?.state==="active";return '<div class="lane"><div class="num">UNIT '+l[0]+'</div><b>'+l[1]+'</b><small>'+l[2]+'</small><div style="margin-top:10px"><span class="state '+(active?"active":"")+'">'+(active?"ACTIVE":"STANDBY")+'</span></div></div>'}).join("")}
async function refresh(){try{const s=await(await fetch("/api/status",{cache:"no-store",headers:adminHeaders()})).json();document.getElementById("connection").textContent=s.read_only?"PUBLIC VIEW • READ ONLY":"LOCAL NODE ONLINE";if(s.read_only){document.getElementById("run").hidden=true;}document.getElementById("progress").textContent=s.progress+"%";document.getElementById("bar").style.width=s.progress+"%";document.getElementById("runstate").textContent=s.phase;document.getElementById("status").textContent=s.status.toUpperCase();document.getElementById("publishing").textContent=s.publishing==="not_published"?"Chưa đăng":s.publishing;document.getElementById("started").textContent=s.started_at||"—";document.getElementById("finished").textContent=s.finished_at||"—";document.getElementById("error").textContent=s.error||"None";document.getElementById("error").className=s.error?"red":"green";const agents=s.agents||[];document.getElementById("activeCount").textContent=agents.filter(a=>a.state==="active").length+" / "+agents.length;document.getElementById("agents").innerHTML=agents.map(a=>'<div class="agent"><div class="avatar">'+esc(a.name.split(" ").map(x=>x[0]).join("").slice(0,2))+'</div><div><b>'+esc(a.name)+'</b><small>'+esc(a.role)+'</small></div><span class="state '+(a.state==="active"?"active":"")+'">'+esc(a.state)+'</span></div>').join("");renderLanes(agents);const workers=Object.values(s.workers||{});document.getElementById("workerGrid").innerHTML=workers.length?workers.map(w=>'<div class="agent"><div class="avatar">WK</div><div><b>'+esc(w.task_id.toUpperCase())+'</b><small>Attempts: '+esc(w.attempts)+' • '+esc(w.updated_at||"")+(w.error?' • '+esc(w.error):'')+'</small></div><span class="state '+(w.status==="running"?"active":w.status==="failed"?"red":"")+'">'+esc(w.status)+'</span></div>').join(""):'<div class="sub">Chưa có worker nào được khởi chạy trong lần chạy này.</div>';const result=s.last_result||{};document.getElementById("execResult").textContent=result.pipeline_execution||"—";document.getElementById("accepted").textContent=result.accepted_count??"—";document.getElementById("sources").textContent=result.source_evidence_count??"—";document.getElementById("output").textContent=result.json_report||"—";document.getElementById("qcStatus").textContent=result.production?.status==="ready_for_human_release_review"?"Passed — cần duyệt người":"Chưa đạt / chưa có";const audit=result.release_audit||{};document.getElementById("auditStatus").textContent=audit.status||"Chưa chạy";document.getElementById("privateReady").textContent=audit.publish_private_ready?"READY — vẫn cần duyệt":"BLOCKED";document.getElementById("publicReady").textContent=audit.publish_public_ready?"READY — không tự đăng":"BLOCKED";const reasons=Array.isArray(audit.reasons)?audit.reasons:[];document.getElementById("auditReasonCount").textContent=audit.status?String(reasons.length):"—";document.getElementById("auditReasons").innerHTML=audit.status?(reasons.length?reasons.map((reason,i)=>'<div>• '+esc(reason)+'</div>').join(''):'Không còn điều kiện bị chặn theo báo cáo.'):'Chưa có báo cáo kiểm tra.';document.getElementById("run").disabled=["starting","running"].includes(s.status);document.getElementById("logs").innerHTML=(s.events||[]).slice().reverse().map(e=>'<div class="event"><time>'+esc(e.time)+'</time><span class="'+esc(e.level)+'">'+esc(e.message)+'</span></div>').join("")||"No events";}catch(e){document.getElementById("connection").textContent="BACKEND OFFLINE";document.getElementById("connection").className="red"}}
async function startRun(){const b=document.getElementById("run");b.disabled=true;try{const r=await fetch("/api/run",{method:"POST",headers:adminHeaders()});const j=await r.json();if(!r.ok)alert(j.error||"Không thể khởi chạy");}catch(e){alert("Không kết nối được Control Tower")}finally{refresh()}}
setInterval(refresh,1500);setInterval(()=>document.getElementById("clock").textContent=new Date().toLocaleString("vi-VN"),1000);refresh();
</script></body></html>"""

ADMIN_TOKEN = os.getenv("BQI_ADMIN_TOKEN", "").strip()


def _authorized_admin(headers) -> bool:
    supplied = str(headers.get("Authorization", ""))
    expected = f"Bearer {ADMIN_TOKEN}" if ADMIN_TOKEN else ""
    return bool(expected) and hmac.compare_digest(supplied, expected)


_ALLOWED_LOCAL_HOSTS = {"127.0.0.1:8765", "localhost:8765"}
_ALLOWED_LOCAL_ORIGINS = {"http://127.0.0.1:8765", "http://localhost:8765"}

def _request_is_localhost(headers, *, require_origin: bool = False) -> bool:
    """Reject unexpected Host headers and cross-origin browser requests.

    Read-only GETs may omit Origin (for direct local clients). State-changing
    POSTs must carry the exact localhost Origin so a cross-site form or fetch
    cannot trigger a pipeline run by relying on a missing Origin header.
    """
    host = str(headers.get("Host", "")).strip().lower()
    if host not in _ALLOWED_LOCAL_HOSTS:
        return False
    origin = headers.get("Origin")
    if require_origin and origin is None:
        return False
    if origin is not None and str(origin).rstrip("/").lower() not in _ALLOWED_LOCAL_ORIGINS:
        return False
    return True


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
            "connect-src 'self'; img-src 'self' data:; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self) -> None:
        if not _request_is_local(self.headers):
            self._send(421, b'{"error":"host not allowed"}', "application/json")
            return
        path = urlparse(self.path).path
        if path == "/":
            self._send(200, _PAGE.encode(), "text/html; charset=utf-8")
        elif path == "/api/status":
            is_admin = PUBLIC_READ_ONLY and _authorized_admin(self.headers)
            snapshot = _snapshot() if (not PUBLIC_READ_ONLY or is_admin) else _public_snapshot()
            if is_admin:
                snapshot["read_only"] = False
            self._send(200, json.dumps(snapshot, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        else:
            self._send(404, b'{"error":"not found"}', "application/json")
    def do_POST(self) -> None:
        if PUBLIC_READ_ONLY:
            if not _authorized_admin(self.headers):
                self._send(401, b'{"error":"admin authorization required"}', "application/json")
                return
            if not _request_is_local(self.headers, require_origin=True):
                self._send(421, b'{"error":"same-origin Render Origin required"}', "application/json")
                return
        elif not _request_is_local(self.headers, require_origin=True):
            self._send(421, b'{"error":"same-origin localhost Origin required"}', "application/json")
            return
        if urlparse(self.path).path != "/api/run":
            self._send(404, b'{"error":"not found"}', "application/json"); return
        with _LOCK:
            if _STATE["status"] in {"starting", "running"}:
                self._send(409, b'{"error":"pipeline already running"}', "application/json"); return
            _STATE.update(status="starting", progress=0, phase="Queued",
                          error=None, publishing="not_published")
        try:
            threading.Thread(target=_run_pipeline, daemon=True).start()
        except Exception as exc:
            with _LOCK:
                _STATE.update(status="failed", phase="Could not start worker",
                              error=f"{type(exc).__name__}: {exc}")
            self._send(500, json.dumps({"error": str(exc)}).encode(), "application/json")
            return
        self._send(202, b'{"accepted":true}', "application/json")
    def log_message(self, fmt: str, *args) -> None:
        return

PUBLIC_READ_ONLY = os.getenv("BQI_PUBLIC_READ_ONLY", "").strip().lower() in {"1", "true", "yes"}
PUBLIC_HOSTNAME = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip().lower()


def _request_is_local(headers, *, require_origin: bool = False) -> bool:
    if PUBLIC_READ_ONLY:
        host = str(headers.get("Host", "")).strip().lower()
        if not PUBLIC_HOSTNAME or host != PUBLIC_HOSTNAME:
            return False
        origin = headers.get("Origin")
        if require_origin and origin is None:
            return False
        if origin is not None:
            from urllib.parse import urlparse as _urlparse
            parsed = _urlparse(str(origin))
            if parsed.scheme != "https" or parsed.netloc.lower() != PUBLIC_HOSTNAME:
                return False
        return True
    return _request_is_localhost(headers, require_origin=require_origin)


def main() -> None:
    host = "0.0.0.0" if PUBLIC_READ_ONLY else "127.0.0.1"
    port = int(os.getenv("PORT", "8765"))
    mode = "PUBLIC READ-ONLY" if PUBLIC_READ_ONLY else "LOCAL CONTROL"
    print(f"BQI.P11 Control Tower ({mode}) listening on {host}:{port}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()

if __name__ == "__main__":
    main()
