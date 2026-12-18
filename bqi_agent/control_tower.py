from __future__ import annotations

"""Local BQI.P11 control tower for the existing production pipeline.

The dashboard reports observed pipeline output. It never fabricates source,
render, QC, or upload success and binds only to localhost by default.
"""
import hashlib
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

_LOCK = threading.RLock()
_STATE = {
    "status": "idle", "progress": 0, "phase": "Standby",
    "started_at": None, "finished_at": None, "publishing": "not_started",
    "last_result": None, "error": None, "agents": [],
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
        return {**_STATE, "agents": [dict(a) for a in _AGENTS], "events": list(_EVENTS)}

def _set_agent(name: str, state: str) -> None:
    with _LOCK:
        for agent in _AGENTS:
            if agent["name"] == name:
                agent["state"] = state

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


def _run_pipeline() -> None:
    run_started_epoch = time.time()
    with _LOCK:
        _STATE.update(status="running", progress=1, phase="Initializing pipeline",
                      started_at=time.strftime("%Y-%m-%d %H:%M:%S"), finished_at=None,
                      publishing="not_published", last_result=None, error=None)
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
                             "collected_count": plan.get("collected_count"),
                             "accepted_count": plan.get("accepted_count"),
                             "source_evidence_count": plan.get("source_evidence_count", 0),
                             "json_report": str(json_path), "markdown_report": str(md_path)},
            )
        if production_ready:
            _event("A fresh long + Short MP4 pair passed saved technical QC. Human release review is still required.", "success")
        else:
            _event("Pipeline code finished, but no fresh long + Short MP4 pair passed technical QC. Production remains blocked.", "warning")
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

_PAGE = r"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>BQI.P11 // CONTROL TOWER</title>
<style>
:root{color-scheme:dark;--bg:#050a0d;--panel:#0a1519;--line:#12343a;--green:#00f5a0;--cyan:#00c8ff;--muted:#7c9b9b;--red:#ff5d73}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 20% 0%,#0b2528 0,transparent 42%),var(--bg);color:#d8f5eb;font:14px ui-monospace,SFMono-Regular,Menlo,monospace}
header{padding:22px 5vw;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;gap:16px;align-items:center}h1{font-size:20px;letter-spacing:3px;color:var(--green);margin:0}small,.muted{color:var(--muted)}.wrap{max-width:1400px;margin:auto;padding:24px 5vw}.grid{display:grid;grid-template-columns:repeat(12,1fr);gap:14px}.panel{background:linear-gradient(145deg,#0b191d,#071014);border:1px solid var(--line);border-radius:10px;padding:18px;box-shadow:0 0 24px #00f5a008}.wide{grid-column:span 8}.side{grid-column:span 4}.third{grid-column:span 4}.full{grid-column:span 12}.metric{font-size:30px;color:var(--green);margin:8px 0}.bar{height:10px;background:#10272b;border-radius:8px;overflow:hidden}.bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,var(--green),var(--cyan));transition:width .4s}.agents{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}.agent{border:1px solid #14343a;border-radius:7px;padding:10px}.agent b{display:block;color:var(--cyan);font-size:12px}.agent span{color:var(--muted);font-size:11px}.dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:#456;margin-right:7px}.active .dot{background:var(--green);box-shadow:0 0 10px var(--green)}button{background:#06352b;border:1px solid var(--green);color:var(--green);padding:12px 18px;border-radius:6px;font:inherit;cursor:pointer}button:disabled{opacity:.4;cursor:not-allowed}.logs{height:330px;overflow:auto;background:#03090b;border:1px solid #102a2e;padding:12px;border-radius:6px}.log{padding:5px 0;border-bottom:1px solid #0c1b1e;overflow-wrap:anywhere}.time{color:#547879}.error{color:var(--red)}.success{color:var(--green)}.warning{color:#ffc66d}.status{color:var(--cyan)}footer{padding:22px;color:var(--muted);font-size:11px;text-align:center}@media(max-width:800px){.wide,.side,.third{grid-column:span 12}.agents{grid-template-columns:1fr}header{align-items:flex-start;flex-direction:column}}
</style></head><body><header><div><h1>BQI.P11 // AUTONOMOUS VIDEO FACTORY</h1><small>NEURAL OPERATIONS CENTER • LOCAL CONTROL NODE</small></div><div id="clock" class="muted">SYSTEM ONLINE</div></header><main class="wrap"><div class="grid">
<section class="panel wide"><small>PIPELINE EXECUTION</small><div class="metric" id="progress">0%</div><div class="bar"><i id="bar"></i></div><p id="phase" class="status">Standby</p><small id="runstate">STATUS: IDLE</small><p style="margin-top:18px"><button id="run" onclick="startRun()">▶ START PRODUCTION PIPELINE</button></p></section>
<section class="panel side"><small>MISSION CONTROL</small><p>Project: <b>BQI.P11</b></p><p>Source: <b>Douyin only</b></p><p>Publishing: <b id="publishing">NOT STARTED</b></p><p class="muted">This pipeline currently prepares plans/media only. It does not upload to YouTube.</p></section>
<section class="panel full"><small>AGENT DEPARTMENT // LIVE STATUS</small><div id="agents" class="agents" style="margin-top:14px"></div></section>
<section class="panel full"><small>LIVE SYSTEM EVENT STREAM</small><div id="logs" class="logs" style="margin-top:12px"></div></section>
<section class="panel third"><small>LAST RUN STARTED</small><p id="started" class="status">—</p></section><section class="panel third"><small>LAST RUN FINISHED</small><p id="finished" class="status">—</p></section><section class="panel third"><small>ERROR / DIAGNOSTICS</small><p id="error" class="muted">No active errors</p></section>
</div></main><footer>BQI.P11 CONTROL TOWER • OBSERVED EVENTS ONLY • NO FABRICATED COMPLETION STATES</footer>
<script>
async function refresh(){try{const s=await(await fetch('/api/status')).json();document.getElementById('progress').textContent=s.progress+'%';document.getElementById('bar').style.width=s.progress+'%';document.getElementById('phase').textContent=s.phase;document.getElementById('runstate').textContent='STATUS: '+s.status.toUpperCase();document.getElementById('publishing').textContent=s.publishing.toUpperCase();document.getElementById('started').textContent=s.started_at||'—';document.getElementById('finished').textContent=s.finished_at||'—';document.getElementById('error').textContent=s.error||'No active errors';document.getElementById('run').disabled=s.status==='running';document.getElementById('agents').innerHTML=s.agents.map(a=>'<div class="agent '+(a.state==='active'?'active':'')+'"><b><i class="dot"></i>'+a.name+'</b><span>'+a.role+' • '+a.state.toUpperCase()+'</span></div>').join('');document.getElementById('logs').innerHTML=s.events.slice().reverse().map(e=>'<div class="log '+e.level+'"><span class="time">['+e.time+']</span> '+esc(e.message)+'</div>').join('');}catch(e){document.getElementById('runstate').textContent='STATUS: API OFFLINE'}}
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function startRun(){const b=document.getElementById('run');b.disabled=true;try{const r=await fetch('/api/run',{method:'POST'});const j=await r.json();if(!r.ok)alert(j.error||'Could not start');}catch(e){alert('Control API unavailable')}finally{refresh()}}
setInterval(refresh,1500);setInterval(()=>document.getElementById('clock').textContent=new Date().toLocaleString('vi-VN'),1000);refresh();
</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code); self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            self._send(200, _PAGE.encode(), "text/html; charset=utf-8")
        elif path == "/api/status":
            self._send(200, json.dumps(_snapshot(), ensure_ascii=False).encode(), "application/json; charset=utf-8")
        else:
            self._send(404, b'{"error":"not found"}', "application/json")
    def do_POST(self) -> None:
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

def main() -> None:
    host = "127.0.0.1"
    port = 8765
    print(f"BQI.P11 Control Tower: http://{host}:{port}")
    print("Localhost only. Keep this process running while using the dashboard.")
    ThreadingHTTPServer((host, port), Handler).serve_forever()

if __name__ == "__main__":
    main()
