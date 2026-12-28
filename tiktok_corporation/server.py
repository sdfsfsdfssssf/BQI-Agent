from __future__ import annotations
import json
import os
import hmac
import re
import uuid
from urllib.parse import urlparse
from engine import AGENTS, DailyScheduler, JobStore, Worker, export_content_markdown, export_trend_editorial_markdown, media_runtime_capabilities
from ai_provider import status as ai_status
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from media_pipeline import MEDIA_ROOT, OUTPUT_ROOT

ROOT = Path(__file__).resolve().parent
CHARTER = json.loads((ROOT / "company.json").read_text(encoding="utf-8"))
PORT = int(os.environ.get("PORT", "8080"))
STORE = JobStore()
RECOVERED_JOBS = STORE.recover_interrupted()
WORKER = Worker(STORE)
SCHEDULER = DailyScheduler(STORE, hour=int(os.environ.get('BQI_SCHEDULE_HOUR_VN', '9')))

PAGE = r"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BQI.P11 | Autonomous Media Corporation</title>
<style>
:root{color-scheme:dark;--bg:#080d14;--panel:#101a27;--line:#203247;--muted:#8ca1b8;--cyan:#55e6e0;--green:#80f0b0;--amber:#f2c879}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 20% 0%,#12283a 0,transparent 42%),var(--bg);color:#e8f1fb;font:14px/1.5 Inter,ui-sans-serif,system-ui,Arial}
header{padding:26px clamp(18px,4vw,54px);border-bottom:1px solid var(--line);display:flex;justify-content:space-between;gap:20px;align-items:center}
.brand{letter-spacing:.16em;color:var(--cyan);font-weight:800;font-size:12px}.sub{color:var(--muted);font-size:12px}
main{padding:26px clamp(18px,4vw,54px);max-width:1500px;margin:auto}.hero{display:flex;justify-content:space-between;gap:24px;align-items:end;margin-bottom:24px}
h1{font-size:clamp(25px,4vw,42px);line-height:1.08;margin:8px 0}.muted{color:var(--muted)}.status{border:1px solid #755a2b;background:#241d11;color:var(--amber);padding:7px 11px;border-radius:999px;font-size:11px;white-space:nowrap}
.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:20px 0}.metric,.panel,.dept,.exec{background:linear-gradient(145deg,#111e2d,#0d1520);border:1px solid var(--line);border-radius:14px}
.metric{padding:16px}.metric b{display:block;font-size:25px;margin-top:6px}.metric span{color:var(--muted);font-size:11px;letter-spacing:.08em}
.section-title{font-size:13px;letter-spacing:.13em;color:var(--cyan);margin:28px 0 12px;text-transform:uppercase}
.board{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px}.exec{padding:14px;min-height:120px}.exec .title{font-weight:700}.exec small{display:block;color:var(--muted);margin-top:8px}
.ceo{max-width:460px;margin:0 auto 14px;text-align:center;border:1px solid #287d81;box-shadow:0 0 28px #39d8d21a}
.depts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.dept{padding:16px}.dept h3{margin:0 0 4px;font-size:15px}.dept .head{color:var(--cyan);font-size:11px}.dept ul{padding-left:18px;color:#bdcbd9}.kpi{border-top:1px solid var(--line);padding-top:10px;color:var(--muted);font-size:11px}
.notice{padding:14px;border:1px solid #755a2b;background:#201b12;border-radius:12px;color:#e9d6ae;margin-top:22px}
footer{padding:22px;color:var(--muted);border-top:1px solid var(--line);font-size:11px;margin-top:36px}
@media(max-width:900px){.board{grid-template-columns:repeat(2,1fr)}.depts{grid-template-columns:repeat(2,1fr)}.metrics{grid-template-columns:repeat(2,1fr)}}
@media(max-width:560px){header,.hero{align-items:flex-start;flex-direction:column}.depts{grid-template-columns:1fr}.board{grid-template-columns:1fr 1fr}}
</style></head><body>
<header><div><div class="brand">BQI.P11 / CORPORATE CONTROL SYSTEM</div><div class="sub">AUTONOMOUS MEDIA • VIETNAM MARKET</div></div><div class="status">INITIALIZED · AGENTS NOT CONNECTED</div></header>
<main><section class="hero"><div><div class="brand">EXECUTIVE OPERATIONS</div><h1>Autonomous Media<br>Corporation</h1><div class="muted">Một công ty truyền thông AI với cơ cấu lãnh đạo, phòng ban, nhiệm vụ và KPI độc lập.</div></div><div class="sub">CONTROL TOWER / v0.1</div></section>
<section class="metrics" id="metrics"></section>
<div class="section-title">01 / Executive Board</div><div class="exec ceo" id="ceo"></div><div class="board" id="board"></div>
<div class="section-title">02 / Departments & Teams</div><div class="depts" id="departments"></div>
<div class="section-title">03 / Task Command</div><section class="exec" style="min-height:0"><p class="muted">Tác vụ nội bộ: audit, nghiên cứu xu hướng, pipeline nội dung, kiểm tra quyền, chất lượng và báo cáo. Nhập chủ đề vào ô nội dung khi tạo brief/pipeline. Cần BQI_ADMIN_TOKEN.</p><div style="display:flex;gap:8px;flex-wrap:wrap"><select id="task-kind"><option value="system_audit">System audit</option><option value="department_report">Department report</option><option value="trend_research">CRO trend research</option><option value="trend_to_editorial">CRO → CCO trend-to-draft</option><option value="ai_task">AI task</option><option value="content_brief">Editorial content brief</option><option value="content_pipeline">Full content pipeline (draft + rights gate)</option><option value="video_render">Render MP4 (licensed video + narration)</option><option value="tts_render">ViPocket Vietnamese TTS (local runtime required)</option><option value="tts_render_donglao">DongLao Vietnamese TTS (optional runtime)</option><option value="rights_review">Rights review</option><option value="quality_review">Quality gate</option><option value="growth_report">Growth report</option><option value="revenue_report">Revenue report</option></select><input id="admin-token" type="password" placeholder="BQI_ADMIN_TOKEN"><input id="task-prompt" type="text" placeholder="Chủ đề / AI task prompt" style="min-width:260px;flex:1"><textarea id="verified-facts" placeholder="Dữ kiện đã kiểm chứng (mỗi dòng một ý; tùy chọn cho content brief/pipeline)" style="min-width:260px;min-height:58px;flex:1;background:#09121d;color:#e8f1fb;border:1px solid #203247;border-radius:8px;padding:9px"></textarea><button onclick="queueTask()">QUEUE TASK</button></div><div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px"><label>VIDEO MP4 (≤50 MB) <input id="video-file" type="file" accept="video/mp4"></label><button onclick="uploadAsset('video','video-file')">UPLOAD VIDEO</button><label>NARRATION WAV (≤15 MB) <input id="audio-file" type="file" accept="audio/wav"></label><button onclick="uploadAsset('audio','audio-file')">UPLOAD AUDIO</button></div><input id="video-asset-id" type="hidden"><input id="audio-asset-id" type="hidden"><div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-top:10px"><input id="rights-owner" placeholder="Chủ sở hữu quyền"><input id="rights-proof" placeholder="Mã hợp đồng / URL bằng chứng"><input id="rights-reviewer" placeholder="Người kiểm tra quyền"><label><input id="rights-commercial" type="checkbox"> Quyền thương mại</label><label><input id="rights-derivative" type="checkbox"> Quyền biên tập/lồng tiếng</label><label><input id="rights-manual" type="checkbox"> Tôi đã kiểm tra và phê duyệt quyền</label></div><div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-top:10px"><input id="quality-render-job" placeholder="ID tác vụ render MP4 để kiểm định"><label><input id="quality-audio-checked" type="checkbox"> Đã nghe kiểm tra âm thanh</label><label><input id="quality-rights-checked" type="checkbox"> Người có thẩm quyền đã xác minh quyền</label><label><input id="quality-export-checked" type="checkbox"> Đã xem lại tệp MP4 đầu ra</label></div><p id="asset-message" class="muted"></p><p id="task-message" class="muted"></p><div id="task-list"></div></section><div class="section-title">04 / Agent Registry</div><section class="exec" id="agent-list" style="min-height:0"></section><div class="section-title">05 / Media Runtime Diagnostics</div><section class="exec" id="media-status" style="min-height:0">Đang kiểm tra công cụ media đã cài sẵn...</section>
<div class="notice"><b>Operational truth:</b> Đây là bảng điều hành và sơ đồ tổ chức đã khởi tạo. Bộ lập lịch hằng ngày đang tự đưa System audit, Department report và CRO → CCO tạo bản thảo từ tín hiệu xu hướng vào hàng đợi (không gọi AI, không phát sinh chi phí AI). Các AI Agent chuyên môn, nghiên cứu xu hướng, sản xuất video, kết nối TikTok và doanh thu chưa được xác minh/kết nối. Không hiển thị số liệu giả.</div>
</main><footer>BQI.P11 • Private business system • No automatic public publishing • No unapproved spending</footer>
<script>
let sessionToken='';
async function boot(){const r=await fetch('/api/company');const c=await r.json();const s=c.initial_state;
const items=[['AI AGENTS ONLINE',s.agents_online],['ACTIVE JOBS',s.active_jobs],['PUBLISHED POSTS',s.published_posts],['VERIFIED REVENUE',s.revenue_vnd.toLocaleString('vi-VN')+' ₫']];
document.getElementById('metrics').innerHTML=items.map(x=>'<div class="metric"><span>'+x[0]+'</span><b>'+x[1]+'</b></div>').join('');
const ceo=c.executive_board.find(x=>x.id==='ceo');document.getElementById('ceo').innerHTML='<div class="brand">CHIEF EXECUTIVE OFFICER</div><div class="title">'+ceo.title+'</div><small>'+ceo.mandate+'</small>';
document.getElementById('board').innerHTML=c.executive_board.filter(x=>x.id!=='ceo'&&x.id!=='owner').map(x=>'<div class="exec"><div class="brand">'+x.id.toUpperCase()+'</div><div class="title">'+x.title+'</div><small>'+x.mandate+'</small></div>').join('');
document.getElementById('departments').innerHTML=c.departments.map(d=>'<article class="dept"><h3>'+d.name+'</h3><div class="head">DEPARTMENT HEAD: '+d.head.toUpperCase()+'</div><ul>'+d.teams.map(t=>'<li>'+t+'</li>').join('')+'</ul><div class="kpi">KPI: '+d.kpis.join(' · ')+'</div></article>').join('');
}
async function uploadAsset(kind,inputId){const token=sessionToken||document.getElementById('admin-token').value.trim();if(token)sessionToken=token;const file=document.getElementById(inputId).files[0];const msg=document.getElementById('asset-message');if(!token||!file){msg.textContent='Nhập token và chọn tệp trước.';return}const limit=kind==='video'?50*1024*1024:15*1024*1024;if(file.size>limit){msg.textContent='Tệp vượt giới hạn '+Math.round(limit/1024/1024)+' MB.';return}msg.textContent='Đang tải lên...';try{const r=await fetch('/api/assets/'+kind,{method:'POST',headers:{'Authorization':'Bearer '+token,'Content-Type':file.type},body:file});const j=await r.json();if(!r.ok)throw new Error(j.error||r.status);document.getElementById(kind==='video'?'video-asset-id':'audio-asset-id').value=j.asset_id;msg.textContent=kind.toUpperCase()+' uploaded · '+j.asset_id}catch(e){msg.textContent='Upload lỗi: '+e.message}}
function safeText(value){const node=document.createElement('span');node.textContent=String(value??'');return node.innerHTML}
async function refreshOps(){try{const token=sessionToken||document.getElementById('admin-token').value.trim();if(token)sessionToken=token;const [jobsResponse,agents,ai,media]=await Promise.all([fetch('/api/jobs',{headers:token?{'Authorization':'Bearer '+token}:{}}),fetch('/api/agents').then(r=>r.json()),fetch('/api/ai-status').then(r=>r.json()),fetch('/api/media-capabilities').then(r=>r.json())]);const jobs=jobsResponse.ok?await jobsResponse.json():[];document.getElementById('task-list').innerHTML=!jobsResponse.ok?'<p class="muted">Nhập BQI_ADMIN_TOKEN để xem tác vụ.</p>':jobs.length?jobs.map(j=>'<div style="padding:12px 0;border-top:1px solid #203247"><b>'+safeText(j.kind)+'</b> · '+safeText(j.status)+' · <span class="muted">'+safeText(j.id)+'</span>'+(j.status==='completed'&&j.kind==='video_render'?' · <a style="color:#80f0b0" href="#" onclick="downloadJob(&quot;video&quot;,'+JSON.stringify(j.id)+');return false">DOWNLOAD MP4</a>':'')+(j.status==='completed'&&['tts_render','tts_render_donglao'].includes(j.kind)?' · <a style="color:#80f0b0" href="#" onclick="downloadJob(&quot;audio&quot;,'+JSON.stringify(j.id)+');return false">DOWNLOAD WAV</a>':'')+(j.status==='completed'&&['content_brief','content_pipeline','trend_to_editorial'].includes(j.kind)?' · <a style="color:#55e6e0" href="#" onclick="downloadJob(&quot;export&quot;,'+JSON.stringify(j.id)+');return false">DOWNLOAD SCRIPT</a>':'')+(j.kind==='ai_task'&&j.result&&j.result.text?'<div style="white-space:pre-wrap;margin-top:8px;line-height:1.65">'+safeText(j.result.text)+'</div>':j.result?'<pre style="white-space:pre-wrap;overflow-wrap:anywhere;color:#c6d6e7">'+safeText(JSON.stringify(j.result,null,2))+'</pre>':'')+(j.error?'<div style="color:#f2c879;margin-top:6px">'+safeText(j.error)+'</div>':'')+'</div>').join(''):'<p class="muted">Chưa có tác vụ.</p>';document.getElementById('agent-list').innerHTML='<div style="padding:9px 0;color:#55e6e0"><b>AI PROVIDER</b> · '+(ai.configured?'CONFIGURED':'NOT CONFIGURED')+' · '+(ai.model||'No model selected')+'</div>'+agents.map(a=>'<div style="padding:7px 0;border-bottom:1px solid #203247"><b>'+a.title+'</b> · '+a.department+' · '+a.state+'</div>').join('');document.getElementById('media-status').innerHTML='<b>'+safeText(media.status)+'</b><p class="muted">Video render: '+(media.video_render_ready?'READY':'NOT READY')+' · Voice synthesis: '+(media.voice_synthesis_ready?'AVAILABLE':'NOT AVAILABLE')+'</p><pre style="white-space:pre-wrap;color:#c6d6e7">'+safeText(JSON.stringify({binaries:media.binaries,python_modules:media.python_modules,vipocket_tts_ready:media.vipocket_tts_ready,vipocket_prerequisites:media.vipocket_prerequisites,donglao_tts_ready:media.donglao_tts_ready,donglao_prerequisites:media.donglao_prerequisites,tts_model_downloaded:media.tts_model_downloaded,tts_dictionary_downloaded:media.tts_dictionary_downloaded,runtime_versions:media.runtime_versions,memory:media.memory},null,2))+'</pre><small class="muted">'+safeText(media.note)+'</small>'}catch(e){}}
async function downloadJob(kind,id){try{if(!sessionToken){document.getElementById('task-message').textContent='Nhập mã quản trị trước khi tải tệp.';return}const r=await fetch('/api/jobs/'+encodeURIComponent(id)+'/'+kind,{headers:{'Authorization':'Bearer '+sessionToken}});if(!r.ok)throw new Error('HTTP '+r.status);const blob=await r.blob();const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='bqi-'+kind+'-'+id+(kind==='video'?'.mp4':kind==='audio'?'.wav':'.md');document.body.appendChild(a);a.click();a.remove();URL.revokeObjectURL(url)}catch(e){document.getElementById('task-message').textContent='Không tải được tệp: '+e.message}}
async function queueTask(){const button=document.querySelector('button[onclick="queueTask()"]');const message=document.getElementById('task-message');const token=document.getElementById('admin-token').value.trim();if(!token){message.textContent='Vui lòng nhập BQI_ADMIN_TOKEN trước khi gửi tác vụ.';message.style.color='#f2c879';document.getElementById('admin-token').focus();return}sessionToken=token;if(button){button.disabled=true;button.textContent='SENDING...'}message.textContent='Đang gửi yêu cầu đến máy chủ...';message.style.color='#55e6e0';try{const r=await fetch('/api/jobs',{method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+token},body:JSON.stringify((()=>{const kind=document.getElementById('task-kind').value;const prompt=document.getElementById('task-prompt').value.trim();let payload={};if(kind==='ai_task')payload={prompt,agent_id:'ceo'};else if(kind==='content_brief'||kind==='content_pipeline'){const facts=document.getElementById('verified-facts').value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);payload={topic:prompt,verified_facts:facts};}else if(kind==='tts_render'||kind==='tts_render_donglao')payload={text:prompt,...(kind==='tts_render_donglao'?{voice_id:'bich-tinh'}:{})};else if(kind==='quality_review')payload={script:prompt,render_job_id:document.getElementById('quality-render-job').value.trim(),audio_checked:document.getElementById('quality-audio-checked').checked,media_rights_cleared:document.getElementById('quality-rights-checked').checked,export_checked:document.getElementById('quality-export-checked').checked};else if(kind==='video_render')payload={video_asset_id:document.getElementById('video-asset-id').value,audio_asset_id:document.getElementById('audio-asset-id').value,rights_evidence:{rights_owner:document.getElementById('rights-owner').value,proof_reference:document.getElementById('rights-proof').value,reviewed_by:document.getElementById('rights-reviewer').value,commercial_use:document.getElementById('rights-commercial').checked?'yes':'',derivative_use:document.getElementById('rights-derivative').checked?'yes':'',manual_approval:document.getElementById('rights-manual').checked}};return {kind,payload}})())});let j={};try{j=await r.json()}catch(_){j={error:'server_response_not_json'}}if(!r.ok){message.textContent='Không gửi được ('+r.status+'): '+(j.error||'Lỗi máy chủ');message.style.color='#f2c879';return}message.textContent='ĐÃ NHẬN TÁC VỤ · '+j.id+' · Đang cập nhật trạng thái bên dưới.';message.style.color='#80f0b0';document.getElementById('admin-token').value='';await refreshOps()}catch(e){message.textContent='Lỗi kết nối: '+e.message;message.style.color='#f2c879'}finally{if(button){button.disabled=false;button.textContent='QUEUE TASK'}}}
refreshOps();setInterval(refreshOps,5000);boot().catch(e=>{document.body.insertAdjacentHTML('beforeend','<p>Dashboard data unavailable.</p>')});
</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def send_json(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def authorized(self):
        expected = os.environ.get("BQI_ADMIN_TOKEN", "")
        return bool(expected) and hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + expected)
    def do_HEAD(self):
        self.send_response(200 if urlparse(self.path).path in ("/", "/health") else 404)
        self.send_header("Content-Length", "0"); self.end_headers()
    def do_POST(self):
        path = urlparse(self.path).path
        if not self.authorized():
            code = 401 if os.environ.get("BQI_ADMIN_TOKEN") else 503
            self.send_json(code, {"error": "admin_token_invalid" if code == 401 else "admin_token_not_configured"})
            return
        if path.startswith("/api/assets/"):
            kind = path.rsplit("/", 1)[-1]
            limits = {"video": 50 * 1024 * 1024, "audio": 15 * 1024 * 1024}
            mime = {"video": "video/mp4", "audio": "audio/wav"}
            length = int(self.headers.get("Content-Length", "0"))
            if kind not in limits or self.headers.get("Content-Type", "").split(";")[0].lower() != mime.get(kind) or length < 1 or length > limits[kind]:
                self.send_json(400, {"error": "invalid_asset_type_or_size"}); return
            MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
            asset_id = uuid.uuid4().hex[:24]
            suffix = ".mp4" if kind == "video" else ".wav"
            target = MEDIA_ROOT / (asset_id + suffix)
            remaining = length
            with target.open("wb") as handle:
                while remaining:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk: break
                    handle.write(chunk); remaining -= len(chunk)
            if remaining:
                target.unlink(missing_ok=True)
                self.send_json(400, {"error": "incomplete_upload"}); return
            self.send_json(201, {"asset_id": asset_id, "kind": kind, "size_bytes": length, "temporary_storage": True}); return
        if path != "/api/jobs":
            self.send_json(404, {"error": "not_found"}); return
        try:
            length = min(int(self.headers.get("Content-Length", "0")), 16384)
            payload = json.loads(self.rfile.read(length) or b"{}")
            job = STORE.enqueue(payload.get("kind", ""), payload.get("payload") or {})
            self.send_json(202, job)
        except (ValueError, json.JSONDecodeError) as exc:
            self.send_json(400, {"error": str(exc)})
    def do_GET(self):
        path = urlparse(self.path).path
        parts = path.strip("/").split("/")
        if path.startswith("/api/jobs") and not self.authorized():
            self.send_json(401, {"error": "admin_token_invalid" if os.environ.get("BQI_ADMIN_TOKEN") else "admin_token_not_configured"}); return
        if len(parts) == 4 and parts[:2] == ["api", "jobs"] and parts[3] == "video":
            job = STORE.get(parts[2])
            if not job or job["kind"] != "video_render" or job["status"] != "completed":
                self.send_json(404, {"error": "rendered_video_not_found"}); return
            if not re.fullmatch(r"[a-f0-9]{12}", parts[2]):
                self.send_json(400, {"error": "invalid_job_id"}); return
            target = (OUTPUT_ROOT / (parts[2] + ".mp4")).resolve()
            if target.parent != OUTPUT_ROOT or not target.is_file():
                self.send_json(404, {"error": "video_file_missing"}); return
            body = target.read_bytes()
            self.send_response(200); self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Disposition", 'attachment; filename="bqi-tiktok-' + parts[2] + '.mp4"')
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
        if len(parts) == 4 and parts[:2] == ["api", "jobs"] and parts[3] == "audio":
            if not re.fullmatch(r"[a-f0-9]{12}", parts[2]):
                self.send_json(400, {"error": "invalid_job_id"}); return
            job = STORE.get(parts[2])
            if not job or job["kind"] not in ("tts_render", "tts_render_donglao") or job["status"] != "completed":
                self.send_json(404, {"error": "generated_audio_not_found"}); return
            tts_root = (MEDIA_ROOT / "tts").resolve()
            target = (tts_root / (parts[2] + ".wav")).resolve()
            if target.parent != tts_root or not target.is_file():
                self.send_json(404, {"error": "audio_file_missing"}); return
            body = target.read_bytes()
            self.send_response(200); self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Disposition", 'attachment; filename="bqi-voice-' + parts[2] + '.wav"')
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
        if len(parts) == 4 and parts[:2] == ["api", "jobs"] and parts[3] == "export":
            job = STORE.get(parts[2])
            if not job or job["kind"] not in ("content_brief", "content_pipeline", "trend_to_editorial"):
                self.send_json(404, {"error": "editorial_export_not_found"}); return
            try:
                exporter = export_trend_editorial_markdown if job["kind"] == "trend_to_editorial" else export_content_markdown
                body = exporter(job).encode("utf-8")
            except ValueError as exc:
                self.send_json(409, {"error": str(exc)}); return
            self.send_response(200)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="bqi-editorial-' + job["id"] + '.md"')
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
        if path == "/api/scheduler-status":
            self.send_json(200, {"enabled": SCHEDULER.is_alive(), "scheduler_mode": "in_process_best_effort", "timezone": "Asia/Ho_Chi_Minh", "daily_run_after_hour": SCHEDULER.hour, "tasks": ["system_audit", "department_report", "trend_to_editorial"], "ai_usage": "not_scheduled", "recovered_jobs_on_startup": RECOVERED_JOBS, "execution": STORE.schedule_diagnostics(), "database": {"backend": STORE.backend, "path": str(STORE.path), "durability": "managed_postgresql" if STORE.backend == "postgresql" else ("ephemeral_filesystem" if str(STORE.path).startswith("/tmp/") else "path_configured_check_host_storage"), "warning": "PostgreSQL connection established at startup." if STORE.backend == "postgresql" else "Render Free may sleep; in-process scheduler stops while asleep and /tmp data is not durable across restarts or deploys."}}); return
        if path == "/api/agents":
            self.send_json(200, AGENTS); return
        if path == "/api/ai-status":
            self.send_json(200, ai_status()); return
        if path == "/api/media-capabilities":
            self.send_json(200, media_runtime_capabilities()); return
        if path == "/api/jobs":
            self.send_json(200, STORE.list()); return
        if path in ("/", "/index.html"):
            body = PAGE.encode()
            self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8")
        elif self.path == "/api/company":
            body = json.dumps(CHARTER, ensure_ascii=False).encode()
            self.send_response(200); self.send_header("Content-Type","application/json; charset=utf-8")
        elif self.path == "/health":
            body = b'{"status":"ok","component":"bqi-tiktok-task-orchestrator","worker":"alive"}'
            self.send_response(200); self.send_header("Content-Type","application/json")
        else:
            body = b'{"error":"not_found"}'
            self.send_response(404); self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, fmt, *args):
        print("http", self.address_string(), fmt % args, flush=True)

if __name__ == "__main__":
    WORKER.start()
    SCHEDULER.start()
    print(f"BQI.P11 TikTok task orchestrator listening on 0.0.0.0:{PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0",PORT),Handler).serve_forever()
