from __future__ import annotations
import json
import os
import hmac
import re
import uuid
from urllib.parse import parse_qs, urlparse
from engine import AGENTS, DailyScheduler, JobStore, Worker, export_content_markdown, export_content_srt, export_trend_editorial_markdown, media_runtime_capabilities
from ai_provider import status as ai_status
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from media_pipeline import MEDIA_ROOT, OUTPUT_ROOT
from piper_tts_provider import synthesize_piper
import hashlib
import secrets
import time
from tiktok_oauth import authorization_url as tiktok_authorization_url, configuration as tiktok_oauth_configuration, exchange_authorization_code, persist_tokens as persist_tiktok_tokens, public_status as tiktok_public_status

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
.media-panel{gap:10px}.upload-progress{height:10px;width:100%;accent-color:#2459d3;margin-top:8px}.media-panel input[type=file]{width:100%;padding:10px;background:var(--panel);border:1px solid var(--line);border-radius:10px}.media-panel label{display:block;margin:8px 0 4px}.media-panel label input[type=checkbox]{width:auto;margin-right:8px}.media-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.media-grid input{width:100%;padding:10px;border:1px solid var(--line);border-radius:10px;background:var(--panel);color:var(--text)}#media-job-status{margin-top:8px}@media(max-width:560px){.media-grid{grid-template-columns:1fr}}@media(max-width:560px){header,.hero{align-items:flex-start;flex-direction:column}.depts{grid-template-columns:1fr}.board{grid-template-columns:1fr 1fr}}

/* BQI mobile-first operations refresh */
:root{color-scheme:light;--bg:#f3f6fb;--panel:#fff;--line:#e1e7f0;--muted:#64748b;--cyan:#2459d3;--green:#16865b;--amber:#9b6818}
body{background:var(--bg);color:#182538;font-family:Inter,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
header{background:#fff;border-bottom:1px solid var(--line);padding:16px clamp(16px,4vw,42px)}
main{max-width:1240px;padding:22px clamp(14px,3vw,30px)}
.metric,.panel,.dept,.exec{background:#fff;border:1px solid var(--line);box-shadow:0 2px 8px #15233a08;border-radius:15px}
.metric span,.muted,.sub,.exec small,.dept ul,.kpi{color:var(--muted)}
.section-title{color:#2459d3;font-size:15px;letter-spacing:0;text-transform:none;font-weight:800}
.exec{min-height:0}
button{background:#2459d3;color:#fff;border:0;border-radius:11px;padding:12px 18px;font-weight:750;cursor:pointer}
button:disabled{opacity:.6}
#admin-token{max-width:240px}
#task-list .job-card{border-top:1px solid var(--line);padding:12px 0}
.draft-preview{margin:10px 0;padding:10px;border:1px solid var(--line);border-radius:10px}.draft-preview summary{cursor:pointer}.draft-preview h4{margin:10px 0 4px}.draft-preview ol{padding-left:20px}.draft-preview li{margin:6px 0}
.progress-track{height:12px;background:#e8edf5;border-radius:20px;overflow:hidden}
.progress-fill{height:100%;width:0;background:linear-gradient(90deg,#2459d3,#20a58d);transition:width .3s}
.progress-line{display:flex;justify-content:space-between;font-weight:750;margin:8px 0}
@media(max-width:560px){header,.hero{align-items:flex-start;flex-direction:column}.hero button{width:100%}.depts{grid-template-columns:1fr}.metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.board{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style></head><body>
<header><div><div class="brand">BQI.P11 / CORPORATE CONTROL SYSTEM</div><div class="sub">AUTONOMOUS MEDIA • VIETNAM MARKET</div></div><div class="status" id="connection-status">ĐANG KIỂM TRA KẾT NỐI</div></header>
<main><section class="hero"><div><div class="brand">EXECUTIVE OPERATIONS</div><h1>Autonomous Media<br>Corporation</h1><div class="muted">Một công ty truyền thông AI với cơ cấu lãnh đạo, phòng ban, nhiệm vụ và KPI độc lập.</div></div><div><button id="run-all" onclick="runCompany()">▶ CHẠY TOÀN BỘ</button><div class="sub">Một lần chạm để chạy quy trình miễn phí</div></div></section>
<section class="metrics" id="metrics"></section>
<div class="section-title">01 / Executive Board</div><div class="exec ceo" id="ceo"></div><div class="board" id="board"></div>
<div class="section-title">02 / Departments & Teams</div><div class="depts" id="departments"></div>
<div class="section-title">03 / Tiến trình công việc</div><section class="exec" style="min-height:0">
<div class="progress-line"><span id="progress-label">Chưa có phiên chạy</span><span id="progress-value">0%</span></div>
<div class="progress-track"><div class="progress-fill" id="progress-fill"></div></div>
<p id="progress-detail" class="muted">Ấn “Chạy toàn bộ” để kiểm tra hệ thống, nghiên cứu xu hướng và tạo bản thảo.</p>
<div id="task-list"></div>
<details style="margin-top:16px"><summary class="muted">Cài đặt kết nối quản trị (chỉ cần thiết lập một lần)</summary>
<p class="muted">Mã quản trị được giữ trong phiên trình duyệt này; không cần nhập lại khi chạy các lần tiếp theo trong cùng phiên.</p>
<div style="display:flex;gap:8px;flex-wrap:wrap"><input id="admin-token" type="password" autocomplete="current-password" placeholder="Mã quản trị BQI"><button onclick="saveAccess()">LƯU KẾT NỐI</button></div><p id="setup-message" class="muted"></p></details>
</section>
<div class="section-title">04 / Media Production</div>
<section class="exec media-panel">
 <h3>Ghép video từ tư liệu đã được cấp quyền</h3>
 <p class="muted">Chọn 1–8 video MP4, tối đa 120 MB tổng cộng, và một tệp thuyết minh WAV tối đa 15 MB. Hệ thống ghép thành MP4 dọc 1080×1920. Hiện chưa có TTS tự động.</p>
 <label for="media-videos">Các đoạn video MP4 (1–8 tệp)</label><input id="media-videos" type="file" accept="video/mp4" multiple>
 <label for="media-audio">Tệp thuyết minh WAV</label><input id="media-audio" type="file" accept="audio/wav">
 <div class="media-grid">
  <div><label for="rights-owner">Chủ sở hữu quyền</label><input id="rights-owner" placeholder="Tên chủ sở hữu / studio"></div>
  <div><label for="rights-proof">Bằng chứng giấy phép / hợp đồng</label><input id="rights-proof" placeholder="Mã hợp đồng hoặc đường dẫn hồ sơ"></div>
  <div><label for="rights-reviewer">Người xác nhận</label><input id="rights-reviewer" placeholder="Tên người đã kiểm tra"></div>
 </div>
 <label><input id="rights-commercial" type="checkbox"> Tôi đã xác minh quyền sử dụng thương mại</label>
 <label><input id="rights-derivative" type="checkbox"> Tôi đã xác minh quyền chỉnh sửa / tạo tác phẩm phái sinh</label>
 <label><input id="rights-approval" type="checkbox"> Tôi xác nhận có giấy phép hợp lệ cho toàn bộ tư liệu đã chọn</label>
 <progress id="media-upload-progress" class="upload-progress" max="100" value="0"></progress>
 <button id="render-media" onclick="runMediaRender()">▶ GHÉP VIDEO</button>
 <p id="media-message" class="muted">Chưa có tác vụ sản xuất video.</p>
 <div id="media-job-status"></div>
</section>
<div class="section-title">05 / Vietnamese Voice Studio</div>
<section class="exec media-panel">
 <h3>Tạo thuyết minh tiếng Việt – Piper v3</h3>
 <p class="muted">5 giọng dựng sẵn Bắc/Nam, không nhân bản giọng người thật. Model MIT; Piper runtime GPL-3.0-or-later. Lần đầu có thể cần chờ dịch vụ Free khởi động.</p>
 <label for="tts-voice">Chọn giọng đọc</label>
 <select id="tts-voice" style="width:100%;padding:11px;border:1px solid var(--line);border-radius:10px;background:var(--panel);color:inherit">
  <option value="0">Ngọc Lan · Miền Bắc · Nữ</option>
  <option value="1">Minh Anh · Miền Bắc · Nữ</option>
  <option value="2">Quang Huy · Miền Bắc · Nam</option>
  <option value="3">Thu Hà · Miền Bắc · Nữ</option>
  <option value="4">Yến Nhi · Miền Nam · Nữ</option>
 </select>
 <label for="tts-text">Nội dung thuyết minh (tối đa 4.000 ký tự)</label>
 <textarea id="tts-text" rows="5" maxlength="4000" placeholder="Dán lời dẫn đã được biên tập và kiểm chứng tại đây..." style="width:100%;padding:12px;border:1px solid var(--line);border-radius:10px;background:var(--panel);color:inherit"></textarea>
 <p id="tts-runtime-status" class="muted">Đang kiểm tra khả năng tạo giọng đọc…</p>
 <button id="tts-generate" onclick="runVietnameseTTS()">▶ TẠO GIỌNG ĐỌC</button>
 <p id="tts-message" class="muted">Chưa có tác vụ TTS.</p>
 <div id="tts-job-status"></div>
</section>
<div class="section-title">06 / TikTok Account</div>
<section class="exec media-panel">
 <h3>Kết nối tài khoản TikTok</h3>
 <p id="tiktok-status" class="muted">Đang kiểm tra kết nối…</p>
 <p id="tiktok-setup-note" class="muted">Đang kiểm tra cấu hình Developer App…</p>
 <button id="tiktok-connect" onclick="connectTikTok()" disabled>↗ KẾT NỐI TIKTOK</button>
 <p class="muted">Chế độ ban đầu chỉ tải video lên hộp thư TikTok dưới dạng bản nháp. Không tự đăng công khai. Quyền đăng trực tiếp cần được TikTok phê duyệt riêng.</p>
 <p><a href="https://developers.tiktok.com/" target="_blank" rel="noopener noreferrer">Mở TikTok for Developers</a> · Thêm sản phẩm Content Posting API và đăng ký đúng Redirect URI hiển thị ở trên.</p>
 <hr><h4>Gửi video đã được CQO duyệt lên TikTok dưới dạng bản nháp</h4>
 <label for="tiktok-render-job">Video MP4 đã dựng</label>
 <select id="tiktok-render-job" onchange="refreshTikTokUploadOptions(latestJobs,tiktokConnected)" style="width:100%;padding:11px;border:1px solid var(--line);border-radius:10px;background:var(--panel);color:inherit"><option value="">Chưa có video đạt điều kiện</option></select>
 <label for="tiktok-quality-job">Kết quả kiểm định CQO</label>
 <select id="tiktok-quality-job" onchange="updateTikTokUploadButton()" style="width:100%;padding:11px;border:1px solid var(--line);border-radius:10px;background:var(--panel);color:inherit"><option value="">Chọn kết quả CQO đạt</option></select>
 <button id="tiktok-upload" onclick="uploadTikTokDraft()" disabled>↗ GỬI LÊN TIKTOK DẠNG BẢN NHÁP</button>
 <p id="tiktok-upload-job-status" class="muted">Chưa gửi video nào lên TikTok.</p>
 <button id="tiktok-upload-refresh" onclick="refreshTikTokUploadStatus()" disabled>CẬP NHẬT TRẠNG THÁI UPLOAD</button>
 <p class="muted">Chỉ video đã qua cổng quyền sử dụng và CQO mới được gửi. Sau khi nhận thông báo, bạn phải mở Hộp thư TikTok để chỉnh sửa và tự đăng. BQI không tự đăng công khai.</p>
</section><div class="notice"><b>Operational truth:</b> Đây là bảng điều hành và sơ đồ tổ chức đã khởi tạo. Bộ lập lịch hằng ngày đang tự đưa System audit, Department report và CRO → CCO tạo bản thảo từ tín hiệu xu hướng vào hàng đợi (không gọi AI, không phát sinh chi phí AI). Các AI Agent chuyên môn, nghiên cứu xu hướng, sản xuất video, kết nối TikTok và doanh thu chưa được xác minh/kết nối. Không hiển thị số liệu giả.</div>
</main><footer>BQI.P11 • Private business system • No automatic public publishing • No unapproved spending</footer>
<script>
let sessionToken=sessionStorage.getItem('bqi_admin_token')||'';
let activeBatch=JSON.parse(sessionStorage.getItem('bqi_active_batch')||'[]');
let activeBatchId=sessionStorage.getItem('bqi_active_batch_id')||'';
let mediaJobId=sessionStorage.getItem('bqi_media_job_id')||'';
let ttsJobId=sessionStorage.getItem('bqi_tts_job_id')||'';
let tiktokUploadJobId=sessionStorage.getItem('bqi_tiktok_upload_job_id')||'';
let latestJobs=[];
let tiktokConnected=false;
const taskNames={tiktok_upload_draft:'Gửi bản nháp TikTok',tts_render_piper:'Tạo thuyết minh Piper',tts_render_vieneu:'Tạo thuyết minh VieNeu',system_audit:'Kiểm tra hệ thống',trend_to_editorial:'Nghiên cứu xu hướng và tạo bản thảo',department_report:'Báo cáo phòng ban',video_render:'Ghép video và thuyết minh'};
const statusNames={queued:'Đang chờ',running:'Đang xử lý',completed:'Hoàn thành',failed:'Thất bại'};
function safeText(v){const n=document.createElement('span');n.textContent=String(v??'');return n.innerHTML}
function saveAccess(){const value=document.getElementById('admin-token').value.trim();if(!value){document.getElementById('setup-message').textContent='Vui lòng nhập mã quản trị.';return}sessionToken=value;sessionStorage.setItem('bqi_admin_token',value);document.getElementById('admin-token').value='';document.getElementById('setup-message').textContent='Đã lưu kết nối trong phiên này.';refreshOps()}
async function boot(){const r=await fetch('/api/company');const c=await r.json();const s=c.initial_state;const metrics=[['AI AGENTS ONLINE',s.agents_online],['ACTIVE JOBS',s.active_jobs],['PUBLISHED POSTS',s.published_posts],['VERIFIED REVENUE','Chưa có dữ liệu']];document.getElementById('metrics').innerHTML=metrics.map(x=>'<div class="metric"><span>'+safeText(x[0])+'</span><b>'+safeText(x[1])+'</b></div>').join('');const ceo=c.executive_board.find(x=>x.id==='ceo');document.getElementById('ceo').innerHTML='<div class="brand">CHIEF EXECUTIVE OFFICER</div><div class="title">'+safeText(ceo.title)+'</div><small>'+safeText(ceo.mandate)+'</small>';document.getElementById('board').innerHTML=c.executive_board.filter(x=>x.id!=='ceo'&&x.id!=='owner').map(x=>'<div class="exec"><div class="brand">'+safeText(x.id.toUpperCase())+'</div><div class="title">'+safeText(x.title)+'</div><small>'+safeText(x.mandate)+'</small></div>').join('');document.getElementById('departments').innerHTML=c.departments.map(d=>'<article class="dept"><h3>'+safeText(d.name)+'</h3><div class="head">PHỤ TRÁCH: '+safeText(d.head.toUpperCase())+'</div><ul>'+d.teams.map(t=>'<li>'+safeText(t)+'</li>').join('')+'</ul><div class="kpi">CHỈ SỐ: '+d.kpis.map(safeText).join(' · ')+'</div></article>').join('')}
async function runCompany(){if(!sessionToken){const d=document.querySelector('details');d.open=true;document.getElementById('setup-message').textContent='Kết nối quản trị một lần để bắt đầu.';document.getElementById('admin-token').focus();return}const button=document.getElementById('run-all');button.disabled=true;button.textContent='ĐANG KHỞI ĐỘNG…';try{const r=await fetch('/api/run-company',{method:'POST',headers:{'Authorization':'Bearer '+sessionToken,'Content-Type':'application/json'},body:'{}'});const j=await r.json();if(!r.ok)throw new Error(j.error||'Không thể khởi động');activeBatch=j.jobs.map(x=>x.id);activeBatchId=j.batch_id||'';sessionStorage.setItem('bqi_active_batch',JSON.stringify(activeBatch));sessionStorage.setItem('bqi_active_batch_id',activeBatchId);document.getElementById('progress-detail').textContent='Máy chủ đã nhận các tác vụ. Tiến độ sẽ tự cập nhật.';await refreshOps()}catch(e){document.getElementById('progress-detail').textContent='Không thể chạy: '+e.message;if(String(e.message).includes('admin_token_invalid')){sessionToken='';sessionStorage.removeItem('bqi_admin_token')}}finally{button.disabled=false;button.textContent='▶ CHẠY TOÀN BỘ'}}
function editorialPreview(d,jobId,draftIndex){
 const formats=d.separate_formats||{};
 const short=(formats.short?.narration||[]).map(x=>'<li>'+safeText(x)+'</li>').join('');
 const long=(formats.long?.narration||[]).map(x=>'<li>'+safeText(x)+'</li>').join('');
 const scenes=(formats.short?.scenes||[]).map(x=>'<li><b>'+safeText(x.time)+' · '+safeText(x.purpose)+'</b><br>'+safeText(x.voiceover)+'<br><span class="muted">Hình ảnh: '+safeText(x.visual)+' · Chữ: '+safeText(x.on_screen_text)+'</span></li>').join('');
 const subtitleActions=jobId?'<p><button onclick="downloadSubtitle(\''+safeText(jobId)+'\',\'short\','+draftIndex+')">TẢI PHỤ ĐỀ NGẮN SRT</button> <button onclick="downloadSubtitle(\''+safeText(jobId)+'\',\'long\','+draftIndex+')">TẢI PHỤ ĐỀ DÀI SRT</button></p>':'';
 return '<details class="draft-preview"><summary><b>'+safeText(d.topic||'Bản thảo')+'</b> · '+safeText(d.workflow_status||'draft')+'</summary>'+
 '<p class="muted">Nguồn: '+safeText(d.trend_evidence?.source||'Chưa có')+' · Quyền tư liệu: CHƯA ĐƯỢC CẤP · Kiểm chứng: BẮT BUỘC</p>'+
 '<h4>Video ngắn · 9:16</h4><ol>'+short+'</ol><h4>Cảnh ngắn</h4><ol>'+scenes+'</ol>'+
 '<h4>Video dài · 16:9</h4><ol>'+long+'</ol>'+subtitleActions+
 '<p class="muted">Bản nháp; chưa có dữ kiện cốt truyện xác minh, chưa được phép sản xuất hoặc đăng.</p></details>';
}
function uploadMediaAsset(path,file,mime,label){
 return new Promise((resolve,reject)=>{
  const xhr=new XMLHttpRequest();xhr.open('POST',path);xhr.setRequestHeader('Authorization','Bearer '+sessionToken);xhr.setRequestHeader('Content-Type',mime);
  const progress=document.getElementById('media-upload-progress');
  xhr.upload.onprogress=event=>{if(event.lengthComputable){progress.value=Math.round(event.loaded/event.total*100);document.getElementById('media-message').textContent=label+' · '+progress.value+'%';}};
  xhr.onload=()=>{let data={};try{data=JSON.parse(xhr.responseText||'{}')}catch(_e){};if(xhr.status<200||xhr.status>=300){reject(new Error(data.error||'asset_upload_failed'));return}resolve(data)};
  xhr.onerror=()=>reject(new Error('network_error_during_upload'));xhr.onabort=()=>reject(new Error('upload_aborted'));xhr.send(file);
 });
}
async function runMediaRender(){
 const message=document.getElementById('media-message'),button=document.getElementById('render-media');
 if(!sessionToken){document.querySelector('details').open=true;message.textContent='Hãy kết nối quản trị trước khi tải tệp.';return}
 const clips=[...document.getElementById('media-videos').files],audio=document.getElementById('media-audio').files[0];
 const owner=document.getElementById('rights-owner').value.trim(),proof=document.getElementById('rights-proof').value.trim(),reviewer=document.getElementById('rights-reviewer').value.trim();
 if(clips.length<1||clips.length>8){message.textContent='Cần chọn từ 1 đến 8 video MP4.';return}
 if(!audio||audio.type!=='audio/wav'){message.textContent='Cần chọn một tệp thuyết minh WAV.';return}
 if(clips.some(x=>x.type!=='video/mp4')){message.textContent='Chỉ chấp nhận video MP4.';return}
 if(clips.reduce((sum,x)=>sum+x.size,0)>120*1024*1024||clips.some(x=>x.size>50*1024*1024)||audio.size>15*1024*1024){message.textContent='Vượt giới hạn dung lượng: video tổng 120 MB, mỗi clip 50 MB, WAV 15 MB.';return}
 if(!owner||!proof||!reviewer||!document.getElementById('rights-commercial').checked||!document.getElementById('rights-derivative').checked||!document.getElementById('rights-approval').checked){message.textContent='Chưa đủ thông tin và xác nhận quyền sử dụng. Không thể tiếp tục.';return}
 button.disabled=true;
 try{
  const progress=document.getElementById('media-upload-progress');progress.value=0;
  const ids=[];
  for(let i=0;i<clips.length;i++){
   message.textContent='Đang tải video '+(i+1)+'/'+clips.length+'…';
   const data=await uploadMediaAsset('/api/assets/video',clips[i],'video/mp4','Video '+(i+1)+'/'+clips.length+' đang tải');ids.push(data.asset_id);
  }
  progress.value=0;message.textContent='Đang tải tệp thuyết minh…';
  const audioData=await uploadMediaAsset('/api/assets/audio',audio,'audio/wav','Thuyết minh đang tải');
  progress.value=100;
  message.textContent='Đang đưa tác vụ ghép video vào hàng đợi…';
  const jobResponse=await fetch('/api/jobs',{method:'POST',headers:{'Authorization':'Bearer '+sessionToken,'Content-Type':'application/json'},body:JSON.stringify({kind:'video_render',payload:{video_asset_ids:ids,audio_asset_id:audioData.asset_id,rights_evidence:{rights_owner:owner,commercial_use:'yes',derivative_use:'yes',proof_reference:proof,reviewed_by:reviewer,manual_approval:true}}})});
  const job=await jobResponse.json();if(!jobResponse.ok)throw new Error(job.error||'render_job_enqueue_failed');
  mediaJobId=job.id;sessionStorage.setItem('bqi_media_job_id',mediaJobId);
  message.textContent='Đã nhận tác vụ '+mediaJobId+'. Trạng thái sẽ tự cập nhật.';
  await refreshOps();
 }catch(e){message.textContent='Không thể tạo video: '+e.message}
 finally{button.disabled=false}
}
async function downloadSubtitle(jobId,formatKey,draftIndex){
 if(!sessionToken){document.getElementById('connection-status').textContent='CẦN ĐĂNG NHẬP';return}
 const query=new URLSearchParams({format:formatKey,draft:String(draftIndex)});
 const response=await fetch('/api/jobs/'+encodeURIComponent(jobId)+'/subtitles?'+query.toString(),{headers:{'Authorization':'Bearer '+sessionToken}});
 if(!response.ok){document.getElementById('progress-detail').textContent='Chưa xuất được phụ đề: '+response.status;return}
 const blob=await response.blob(),url=URL.createObjectURL(blob),link=document.createElement('a');
 link.href=url;link.download='bqi-p11-'+jobId+'-'+formatKey+'.srt';document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);
}
async function downloadMediaVideo(){
 if(!mediaJobId||!sessionToken)return;
 const response=await fetch('/api/jobs/'+mediaJobId+'/video',{headers:{'Authorization':'Bearer '+sessionToken}});
 if(!response.ok){document.getElementById('media-message').textContent='Chưa tải được video: '+response.status;return}
 const blob=await response.blob(),url=URL.createObjectURL(blob),link=document.createElement('a');
 link.href=url;link.download='bqi-p11-'+mediaJobId+'.mp4';document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);
}
async function runVietnameseTTS(){
 const text=document.getElementById('tts-text').value.trim(),voice=document.getElementById('tts-voice').value;
 const message=document.getElementById('tts-message'),button=document.getElementById('tts-generate');
 if(!sessionToken){document.querySelector('details').open=true;message.textContent='Hãy kết nối quản trị trước khi tạo giọng đọc.';return}
 if(!text||text.length>4000){message.textContent='Nhập lời dẫn từ 1 đến 4.000 ký tự.';return}
 button.disabled=true;message.textContent='Đang gửi tác vụ tổng hợp giọng đọc…';
 try{
  const response=await fetch('/api/jobs',{method:'POST',headers:{'Authorization':'Bearer '+sessionToken,'Content-Type':'application/json'},body:JSON.stringify({kind:'tts_render_piper',payload:{text,speaker_id:Number(voice)}})});
  const job=await response.json();if(!response.ok)throw new Error(job.error||'tts_job_enqueue_failed');
  ttsJobId=job.id;sessionStorage.setItem('bqi_tts_job_id',ttsJobId);message.textContent='Đã nhận tác vụ '+ttsJobId+'. Đang xử lý.';await refreshOps();
 }catch(e){message.textContent='Không thể tạo giọng đọc: '+e.message}
 finally{button.disabled=false}
}
async function downloadTTSAudio(){
 if(!ttsJobId||!sessionToken)return;
 const response=await fetch('/api/jobs/'+ttsJobId+'/audio',{headers:{'Authorization':'Bearer '+sessionToken}});
 if(!response.ok){document.getElementById('tts-message').textContent='Chưa tải được WAV: '+response.status;return}
 const blob=await response.blob(),url=URL.createObjectURL(blob),link=document.createElement('a');
 link.href=url;link.download='bqi-p11-voice-'+ttsJobId+'.wav';document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);
}
async function refreshTtsStatus(){
 const response=await fetch('/api/media-capabilities');
 if(!response.ok)throw new Error('Không đọc được trạng thái TTS');
 const capability=await response.json(),ready=!!(capability.piper_remote_tts_configured||capability.vieneu_tts_ready);
 const memory=capability.memory?.container_limit_bytes;
 const memoryLabel=Number.isFinite(memory)?Math.round(memory/1048576)+' MB':'không xác định';
 const blockers=Object.entries(capability.vieneu_prerequisites||{}).filter(([,ok])=>!ok).map(([key])=>({enabled:'chưa bật adapter TTS',python_sdk:'chưa cài SDK vieneu',memory_limit_at_least_2gb:'RAM không đạt ngưỡng 2 GB'}[key]||key));
 document.getElementById('tts-runtime-status').textContent=(capability.piper_remote_tts_configured?'Piper v3 đã cấu hình trên dịch vụ riêng. Lần đầu có thể cần chờ máy chủ thức dậy.':ready?'VieNeu đã sẵn sàng để tạo WAV.':'TTS đang khóa an toàn: '+blockers.join(' · '))+' · RAM ứng dụng chính: '+memoryLabel;
 document.getElementById('tts-generate').disabled=!ready;
}
function updateTikTokUploadButton(){
 const renderId=document.getElementById('tiktok-render-job').value;
 const qualityId=document.getElementById('tiktok-quality-job').value;
 document.getElementById('tiktok-upload').disabled=!(tiktokConnected&&renderId&&qualityId);
}
function refreshTikTokUploadOptions(jobs,connected){
 latestJobs=jobs||[];tiktokConnected=!!connected;
 const render=document.getElementById('tiktok-render-job'),quality=document.getElementById('tiktok-quality-job');
 const oldRender=render.value,oldQuality=quality.value;
 const renderJobs=latestJobs.filter(j=>j.kind==='video_render'&&j.status==='completed'&&j.result?.video_path);
 render.innerHTML='<option value="">Chọn video MP4 đã dựng…</option>'+renderJobs.map(j=>'<option value="'+safeText(j.id)+'">'+safeText(j.id)+' · '+safeText(j.result?.file_size_bytes||'')+' bytes</option>').join('');
 if(renderJobs.some(j=>j.id===oldRender))render.value=oldRender;
 const qualityJobs=latestJobs.filter(j=>j.kind==='quality_review'&&j.status==='completed'&&j.result?.publishable===true&&j.payload?.render_job_id===render.value);
 quality.innerHTML='<option value="">Chọn kiểm định CQO đạt…</option>'+qualityJobs.map(j=>'<option value="'+safeText(j.id)+'">'+safeText(j.id)+' · CQO PASS</option>').join('');
 if(qualityJobs.some(j=>j.id===oldQuality))quality.value=oldQuality;
 updateTikTokUploadButton();
}
async function uploadTikTokDraft(){
 const renderId=document.getElementById('tiktok-render-job').value,qualityId=document.getElementById('tiktok-quality-job').value;
 if(!renderId||!qualityId||!tiktokConnected)return;
 if(!window.confirm('Xác nhận gửi video đã qua CQO lên TikTok dưới dạng BẢN NHÁP? Video chưa được đăng công khai.'))return;
 const status=document.getElementById('tiktok-upload-job-status'),button=document.getElementById('tiktok-upload');
 button.disabled=true;status.textContent='Đang xếp hàng gửi bản nháp…';
 try{
  const response=await fetch('/api/tiktok/upload-draft',{method:'POST',headers:{'Authorization':'Bearer '+sessionToken,'Content-Type':'application/json'},body:JSON.stringify({render_job_id:renderId,quality_review_job_id:qualityId,confirm_draft_upload:true})});
  const data=await response.json();
  if(!response.ok){status.textContent='Chưa gửi được: '+(data.error||response.status);return}
  tiktokUploadJobId=data.id;sessionStorage.setItem('bqi_tiktok_upload_job_id',tiktokUploadJobId);
  status.textContent='Đã xếp hàng tác vụ '+data.id+'. Đang tải video lên TikTok…';
  await refreshOps();
 }catch(e){status.textContent='Lỗi gửi bản nháp: '+e.message}
 finally{updateTikTokUploadButton()}
}
async function refreshTikTokUploadStatus(){
 if(!tiktokUploadJobId||!sessionToken)return;
 const status=document.getElementById('tiktok-upload-job-status'),button=document.getElementById('tiktok-upload-refresh');
 button.disabled=true;status.textContent='Đang kiểm tra trạng thái TikTok…';
 try{
  const response=await fetch('/api/tiktok/upload-status',{method:'POST',headers:{'Authorization':'Bearer '+sessionToken,'Content-Type':'application/json'},body:JSON.stringify({job_id:tiktokUploadJobId})});
  const data=await response.json();
  if(!response.ok){status.textContent='Chưa lấy được trạng thái: '+(data.error||response.status);return}
  status.textContent='TikTok: '+data.status+(data.fail_reason?' · '+data.fail_reason:'')+(data.status==='SEND_TO_USER_INBOX'?' · Mở Hộp thư TikTok để hoàn tất bản nháp.':'');
 }catch(e){status.textContent='Lỗi kiểm tra trạng thái: '+e.message}
 finally{button.disabled=false}
}
async function connectTikTok(){
 const button=document.getElementById('tiktok-connect'),note=document.getElementById('tiktok-setup-note');
 if(!sessionToken){note.textContent='Hãy đăng nhập quản trị trước khi kết nối TikTok.';return}
 button.disabled=true;note.textContent='Đang khởi tạo kết nối an toàn…';
 try{
  const response=await fetch('/api/tiktok/oauth/start',{method:'POST',headers:{'Authorization':'Bearer '+sessionToken,'Content-Type':'application/json'},body:'{}'});
  const data=await response.json();
  if(!response.ok){note.textContent='Chưa thể kết nối. Cần cấu hình: '+(data.missing||[]).join(', ')+' · Redirect URI: '+(data.redirect_uri||'');return}
  window.location.href=data.authorization_url;
 }catch(e){note.textContent='Lỗi khởi tạo OAuth: '+e.message}
 finally{button.disabled=false}
}
async function refreshOps(){try{await refreshTtsStatus();if(!sessionToken){document.getElementById('connection-status').textContent='CHƯA KẾT NỐI';return}const authHeaders={'Authorization':'Bearer '+sessionToken};const [jobsResponse,schedulerResponse,tiktokResponse]=await Promise.all([fetch('/api/jobs',{headers:authHeaders}),fetch('/api/scheduler-status'),fetch('/api/tiktok/status',{headers:authHeaders})]);if(!jobsResponse.ok)throw new Error('Mã quản trị không hợp lệ');const jobs=await jobsResponse.json(),scheduler=await schedulerResponse.json(),tiktok=await tiktokResponse.json();refreshTikTokUploadOptions(jobs,tiktok.connected);document.getElementById('connection-status').textContent='ĐÃ KẾT NỐI';document.getElementById('tiktok-status').textContent=tiktok.connected?'ĐÃ KẾT NỐI · open_id '+safeText(tiktok.open_id||'')+' · Quyền: '+safeText(tiktok.granted_scopes.join(', ')):'CHƯA KẾT NỐI TÀI KHOẢN TIKTOK';document.getElementById('tiktok-connect').disabled=!tiktok.configured;document.getElementById('tiktok-connect').textContent=tiktok.connected?'↻ KẾT NỐI LẠI TIKTOK':'↗ KẾT NỐI TIKTOK';document.getElementById('tiktok-setup-note').textContent=tiktok.configured?(tiktok.connected?'Tài khoản đã liên kết. Quy trình hiện chỉ cho phép tải bản nháp.':'Sẵn sàng mở TikTok để cấp quyền.'):'Thiếu cấu hình Developer App: '+tiktok.missing.join(', ')+' · Đăng ký Redirect URI: '+tiktok.redirect_uri;const uploadJob=tiktokUploadJobId?jobs.find(j=>j.id===tiktokUploadJobId):jobs.find(j=>j.kind==='tiktok_upload_draft');if(uploadJob&&!tiktokUploadJobId){tiktokUploadJobId=uploadJob.id;sessionStorage.setItem('bqi_tiktok_upload_job_id',tiktokUploadJobId)}document.getElementById('tiktok-upload-refresh').disabled=!(uploadJob&&['completed','failed'].includes(uploadJob.status)&&uploadJob.result?.publish_id);if(uploadJob){const result=uploadJob.result||{};document.getElementById('tiktok-upload-job-status').textContent=uploadJob.status==='failed'?(result.publish_id?'Upload gián đoạn · '+(result.tiktok_status||'Cần kiểm tra trạng thái')+' · '+(result.fail_reason||''):'Tải lên thất bại: '+(uploadJob.error||'Không rõ nguyên nhân')):uploadJob.status==='completed'?'Tác vụ '+uploadJob.id+' · '+(result.status==='draft_upload_transfer_failed'?'Truyền tệp gián đoạn; hãy kiểm tra trạng thái TikTok trước khi thử lại. ':'')+(result.tiktok_status||'Đang xử lý')+' · '+(result.fail_reason||'')+' · '+(result.next_step||''):'Tác vụ '+uploadJob.id+' · '+(statusNames[uploadJob.status]||uploadJob.status)}const ttsJob=ttsJobId?jobs.find(j=>j.id===ttsJobId):null;
 document.getElementById('tts-job-status').innerHTML=ttsJob?'<p><b>'+safeText(taskNames[ttsJob.kind]||ttsJob.kind)+'</b> · '+safeText(statusNames[ttsJob.status]||ttsJob.status)+'</p>'+(ttsJob.status==='completed'?'<button onclick="downloadTTSAudio()">TẢI THUYẾT MINH WAV</button>':'')+(ttsJob.error?'<p class="muted">'+safeText(ttsJob.error)+'</p>':''):'<p class="muted">Chưa có tác vụ tạo giọng đọc.</p>';
 const mediaJob=mediaJobId?jobs.find(j=>j.id===mediaJobId):null;document.getElementById('media-job-status').innerHTML=mediaJob?'<p><b>'+safeText(taskNames[mediaJob.kind]||mediaJob.kind)+'</b> · '+safeText(statusNames[mediaJob.status]||mediaJob.status)+'</p>'+(mediaJob.status==='completed'?'<button onclick="downloadMediaVideo()">TẢI VIDEO MP4</button>':'')+(mediaJob.error?'<p class="muted">'+safeText(mediaJob.error)+'</p>':''):'<p class="muted">Chưa có tác vụ ghép video.</p>';const latestBatchId=activeBatchId||(jobs.find(j=>j.payload?.trigger==='one_click_company_run'&&j.payload?.batch_id)?.payload.batch_id)||'';const selected=activeBatch.length?activeBatch.map(id=>jobs.find(j=>j.id===id)).filter(Boolean):(latestBatchId?jobs.filter(j=>j.payload?.batch_id===latestBatchId):[]);const done=selected.filter(j=>j.status==='completed').length,running=selected.filter(j=>j.status==='running').length,failed=selected.filter(j=>j.status==='failed').length;const percent=selected.length?Math.round((done+running*.5)/selected.length*100):0;document.getElementById('progress-value').textContent=percent+'%';document.getElementById('progress-fill').style.width=percent+'%';document.getElementById('progress-label').textContent=selected.length?(done===selected.length?'Phiên chạy hoàn tất':failed?'Có tác vụ thất bại':running?'Đang thực hiện':'Đang chờ xử lý'):'Chưa có phiên chạy';document.getElementById('progress-detail').textContent=selected.length?done+'/'+selected.length+' tác vụ hoàn thành · '+running+' đang chạy · '+failed+' thất bại · Lịch nền: '+(scheduler.enabled?'đang bật':'không hoạt động'):'Ấn “Chạy toàn bộ” để bắt đầu.';document.getElementById('task-list').innerHTML=selected.map(j=>'<div class="job-card"><b>'+safeText(taskNames[j.kind]||j.kind)+'</b> · '+safeText(statusNames[j.status]||j.status)+(j.kind==='trend_to_editorial'&&j.result?'<div class="muted">Nguồn kiểm tra: '+safeText(j.result.research_summary?.sources_checked??'—')+' · Bản thảo: '+safeText(j.result.draft_count??0)+' · Chưa cho phép đăng tự động</div>'+(j.result.editorial_drafts||[]).map((d,i)=>editorialPreview(d,j.id,i)).join(''):'')+(j.error?'<div style="color:#bd4141">'+safeText(j.error)+'</div>':'')+'</div>').join('')||'<p class="muted">Chưa có tác vụ.</p>'}catch(e){document.getElementById('connection-status').textContent='CẦN KIỂM TRA';document.getElementById('progress-detail').textContent=e.message}}
boot().catch(()=>{});refreshOps();setInterval(refreshOps,4000);
</script></body></html>"""

def safe_request_log_path(request_path):
    """Strip query parameters so OAuth codes and state never enter request logs."""
    return urlparse(request_path).path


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
        if path == "/api/tiktok/oauth/start":
            config = tiktok_oauth_configuration()
            if not config["configured"]:
                self.send_json(409, {"error": "tiktok_oauth_not_configured", "missing": config["missing"], "redirect_uri": config["redirect_uri"]}); return
            state = secrets.token_urlsafe(32)
            state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
            STORE.save_tiktok_oauth_state(state_hash, time.time() + 600)
            self.send_json(200, {"authorization_url": tiktok_authorization_url(state), "scopes": config["scopes"], "posting_mode": "draft_upload_only"}); return
        if path == "/api/tiktok/upload-draft":
            try:
                length = min(int(self.headers.get("Content-Length", "0")), 8192)
                payload = json.loads(self.rfile.read(length) or b"{}")
                if payload.get("confirm_draft_upload") is not True:
                    self.send_json(400, {"error": "explicit_draft_upload_confirmation_required"}); return
                if not STORE.get_tiktok_oauth_tokens():
                    self.send_json(409, {"error": "tiktok_account_not_connected"}); return
                render_id = str(payload.get("render_job_id", ""))
                quality_id = str(payload.get("quality_review_job_id", ""))
                render_job = STORE.get(render_id)
                quality_job = STORE.get(quality_id)
                if not render_job or render_job.get("kind") != "video_render" or render_job.get("status") != "completed":
                    self.send_json(409, {"error": "completed_video_render_required"}); return
                if not quality_job or quality_job.get("kind") != "quality_review" or quality_job.get("status") != "completed":
                    self.send_json(409, {"error": "completed_quality_review_required"}); return
                if (quality_job.get("payload") or {}).get("render_job_id") != render_id or (quality_job.get("result") or {}).get("publishable") is not True:
                    self.send_json(409, {"error": "cqo_quality_and_rights_gate_not_passed"}); return
                video_path = Path(str((render_job.get("result") or {}).get("video_path", ""))).resolve()
                if video_path.parent != OUTPUT_ROOT.resolve() or video_path.suffix.lower() != ".mp4" or not video_path.is_file():
                    self.send_json(409, {"error": "rendered_video_file_not_available"}); return
                if video_path.stat().st_size > 256 * 1024 * 1024:
                    self.send_json(413, {"error": "tiktok_video_exceeds_256mb_limit"}); return
                with video_path.open("rb") as handle:
                    if handle.read(12)[4:8] != b"ftyp":
                        self.send_json(409, {"error": "rendered_file_is_not_valid_mp4"}); return
                existing_upload = next((item for item in STORE.list(100)
                    if item.get("kind") == "tiktok_upload_draft"
                    and (item.get("payload") or {}).get("render_job_id") == render_id
                    and (item.get("status") in ("queued", "running")
                         or ((item.get("result") or {}).get("publish_id")
                             and (item.get("result") or {}).get("tiktok_status") != "FAILED"))), None)
                if existing_upload:
                    self.send_json(409, {"error": "tiktok_draft_upload_already_started", "job_id": existing_upload["id"]}); return
                job = STORE.enqueue("tiktok_upload_draft", {
                    "video_path": str(video_path),
                    "render_job_id": render_id,
                    "quality_review_job_id": quality_id,
                    "quality_review_passed": True,
                    "user_confirmed_draft_upload": True,
                })
                self.send_json(202, job); return
            except (ValueError, json.JSONDecodeError) as exc:
                self.send_json(400, {"error": str(exc)}); return
        if path == "/api/tiktok/upload-status":
            try:
                length = min(int(self.headers.get("Content-Length", "0")), 4096)
                payload = json.loads(self.rfile.read(length) or b"{}")
                upload_job = STORE.get(str(payload.get("job_id", "")))
                if not upload_job or upload_job.get("kind") != "tiktok_upload_draft" or upload_job.get("status") not in ("completed", "failed"):
                    self.send_json(409, {"error": "completed_tiktok_draft_upload_required"}); return
                publish_id = (upload_job.get("result") or {}).get("publish_id")
                if not publish_id:
                    self.send_json(409, {"error": "tiktok_publish_id_missing"}); return
                from tiktok_oauth import get_valid_access_token
                from tiktok_posting import fetch_upload_status
                status = fetch_upload_status(publish_id, get_valid_access_token(STORE))
                updated_result = dict(upload_job.get("result") or {})
                updated_result.update(status)
                remote_status = status.get("status")
                job_status = "completed" if remote_status in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE") else "failed" if remote_status == "FAILED" else None
                STORE.update_result(upload_job["id"], updated_result, job_status)
                self.send_json(200, {"publish_id": publish_id, **status}); return
            except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
                self.send_json(409, {"error": str(exc)}); return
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
        if path == "/api/run-company":
            try:
                batch_id = uuid.uuid4().hex[:12]
                batch = [
                    ("system_audit", {"trigger": "one_click_company_run", "batch_id": batch_id}),
                    ("trend_to_editorial", {"trigger": "one_click_company_run", "batch_id": batch_id, "max_drafts": 5}),
                    ("department_report", {"trigger": "one_click_company_run", "batch_id": batch_id}),
                ]
                jobs = [STORE.enqueue(kind, payload) for kind, payload in batch]
                self.send_json(202, {"status": "accepted", "batch_id": batch_id, "jobs": jobs})
            except ValueError as exc:
                self.send_json(400, {"error": str(exc)})
            return
        if path != "/api/jobs":
            self.send_json(404, {"error": "not_found"}); return
        try:
            length = min(int(self.headers.get("Content-Length", "0")), 16384)
            payload = json.loads(self.rfile.read(length) or b"{}")
            if payload.get("kind") == "tiktok_upload_draft":
                self.send_json(400, {"error": "use_cqo_gated_tiktok_upload_endpoint"}); return
            job = STORE.enqueue(payload.get("kind", ""), payload.get("payload") or {})
            self.send_json(202, job)
        except (ValueError, json.JSONDecodeError) as exc:
            self.send_json(400, {"error": str(exc)})
    def do_GET(self):
        path = urlparse(self.path).path
        parts = path.strip("/").split("/")
        if path == "/oauth/tiktok/callback":
            query = parse_qs(urlparse(self.path).query)
            code = (query.get("code") or [""])[0]
            state = (query.get("state") or [""])[0]
            if (query.get("error") or [""])[0]:
                self.send_response(303); self.send_header("Location", "/?tiktok=denied"); self.end_headers(); return
            if not code or not state or len(state) > 256:
                self.send_json(400, {"error": "tiktok_oauth_callback_invalid"}); return
            state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
            if not STORE.consume_tiktok_oauth_state(state_hash):
                self.send_json(400, {"error": "tiktok_oauth_state_invalid_or_expired"}); return
            try:
                token_data = exchange_authorization_code(code)
                granted = {scope.strip() for scope in str(token_data.get("scope", "")).replace(" ", ",").split(",") if scope.strip()}
                if "video.upload" not in granted:
                    raise RuntimeError("tiktok_video_upload_scope_missing")
                persist_tiktok_tokens(STORE, token_data)
                self.send_response(303); self.send_header("Location", "/?tiktok=connected"); self.end_headers(); return
            except Exception as exc:
                print("TIKTOK_OAUTH_CALLBACK_FAILED", type(exc).__name__, str(exc)[:120], flush=True)
                self.send_response(303); self.send_header("Location", "/?tiktok=error"); self.end_headers(); return
        if path.startswith("/api/tiktok/") and not self.authorized():
            self.send_json(401, {"error": "admin_token_invalid" if os.environ.get("BQI_ADMIN_TOKEN") else "admin_token_not_configured"}); return
        if path == "/api/tiktok/status":
            self.send_json(200, tiktok_public_status(STORE)); return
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
            if not job or job["kind"] not in ("tts_render", "tts_render_donglao", "tts_render_vieneu", "tts_render_piper") or job["status"] != "completed":
                self.send_json(404, {"error": "generated_audio_not_found"}); return
            tts_root = (MEDIA_ROOT / "tts").resolve()
            target = (tts_root / (parts[2] + ".wav")).resolve()
            if target.parent != tts_root or not target.is_file():
                self.send_json(404, {"error": "audio_file_missing"}); return
            body = target.read_bytes()
            self.send_response(200); self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Disposition", 'attachment; filename="bqi-voice-' + parts[2] + '.wav"')
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
        if len(parts) == 4 and parts[:2] == ["api", "jobs"] and parts[3] == "subtitles":
            job = STORE.get(parts[2])
            if not job or job["kind"] not in ("content_brief", "content_pipeline", "trend_to_editorial"):
                self.send_json(404, {"error": "editorial_subtitle_export_not_found"}); return
            query = parse_qs(urlparse(self.path).query)
            format_key = (query.get("format") or ["short"])[0]
            export_job = job
            if job["kind"] == "trend_to_editorial":
                drafts = (job.get("result") or {}).get("editorial_drafts") or []
                try:
                    draft_index = int((query.get("draft") or ["0"])[0])
                except (TypeError, ValueError):
                    self.send_json(400, {"error": "subtitle_draft_index_invalid"}); return
                if draft_index < 0 or draft_index >= len(drafts):
                    self.send_json(404, {"error": "editorial_draft_not_found"}); return
                draft = drafts[draft_index]
                export_job = {"result": {"status": "draft_ready", "topic": draft.get("topic"), "separate_formats": draft.get("separate_formats")}}
            try:
                body = export_content_srt(export_job, format_key).encode("utf-8")
            except ValueError as exc:
                self.send_json(409, {"error": str(exc)}); return
            self.send_response(200)
            self.send_header("Content-Type", "application/x-subrip; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="bqi-subtitles-' + job["id"] + '-' + format_key + '.srt"')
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
        # OAuth callbacks carry one-time codes and CSRF state in the query string.
        safe_path = safe_request_log_path(self.path)
        print("http", self.address_string(), self.command, safe_path, flush=True)

def run_optional_piper_remote_selftest():
    """Perform one opt-in server-to-server WAV check without blocking app availability."""
    if os.environ.get("BQI_PIPER_REMOTE_SELFTEST_ON_START", "").strip().lower() not in {"1", "true", "yes"}:
        return
    job_id = uuid.uuid4().hex[:12]
    output_path = None
    try:
        result = synthesize_piper(
            "Xin chào, đây là kiểm tra kết nối giọng đọc BQI.P11.",
            job_id,
            4,
        )
        output_path = Path(result["audio_path"])
        size = output_path.stat().st_size
        print(
            "PIPER_REMOTE_SELFTEST_PASS "
            f"voice={result.get('voice_name')} duration_seconds={result.get('duration_seconds')} "
            f"output_bytes={size}",
            flush=True,
        )
    except Exception as exc:
        print(f"PIPER_REMOTE_SELFTEST_FAILED error={type(exc).__name__}:{str(exc)[:120]}", flush=True)
    finally:
        if output_path is not None:
            try:
                output_path.unlink(missing_ok=True)
            except OSError:
                pass


if __name__ == "__main__":
    run_optional_piper_remote_selftest()
    WORKER.start()
    SCHEDULER.start()
    print(f"BQI.P11 TikTok task orchestrator listening on 0.0.0.0:{PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0",PORT),Handler).serve_forever()