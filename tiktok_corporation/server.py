from __future__ import annotations
import json
import os
import hmac
import re
import uuid
from urllib.parse import parse_qs, urlparse
from engine import AGENTS, DailyScheduler, JobStore, Worker, export_content_markdown, export_content_srt, export_editorial_bundle, export_trend_editorial_markdown, media_runtime_capabilities
from ai_provider import status as ai_status
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from media_pipeline import MEDIA_ROOT, OUTPUT_ROOT
from piper_tts_provider import synthesize_piper, status as piper_tts_status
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

/* Executive dashboard redesign — BQI.P11 */
:root{color-scheme:light;--bg:#f4f7fc;--panel:#fff;--line:#e4eaf3;--muted:#68788f;--cyan:#3567d8;--green:#16845d;--amber:#a66c12}
html{scroll-behavior:smooth;scroll-padding-top:86px}
body{background:linear-gradient(180deg,#edf3ff 0,#f6f8fc 260px,#f6f8fc 100%);color:#18263b;font-size:14px}
header{position:sticky;top:0;z-index:30;background:rgba(255,255,255,.94);backdrop-filter:blur(16px);border-bottom:1px solid #dfe7f2;padding:12px clamp(14px,3vw,38px);min-height:68px;box-shadow:0 5px 22px #18345b0a}
.brand{color:#2857b8;letter-spacing:.1em;font-size:11px}
header .sub{font-size:11px;letter-spacing:.04em}
.status{border:1px solid #d6e1f1;background:#f2f6fc;color:#45617f;font-weight:800;padding:8px 12px}
main{max-width:1440px;padding:26px clamp(14px,3vw,38px) 48px}
.hero{position:relative;overflow:hidden;align-items:center;background:linear-gradient(120deg,#101f3c 0%,#173b70 56%,#2459a8 100%);border-radius:22px;padding:clamp(22px,4vw,42px);color:#fff;box-shadow:0 18px 48px #173b7026;margin-bottom:22px}
.hero:after{content:"";position:absolute;width:330px;height:330px;border:1px solid #ffffff20;border-radius:50%;right:8%;top:-190px;box-shadow:0 0 0 35px #ffffff08,0 0 0 70px #ffffff05;pointer-events:none}
.hero .brand,.hero .muted,.hero .sub{color:#c5d8fa}
.hero h1{font-size:clamp(28px,4.2vw,48px);letter-spacing:-.035em;margin:12px 0}
.hero button{background:#fff;color:#183b72;box-shadow:0 8px 20px #071a382c;padding:14px 20px}
.hero button:hover{transform:translateY(-1px);box-shadow:0 12px 24px #071a3835}
.hero .sub{margin-top:8px}
.metrics{grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin:18px 0 30px}
.metric{position:relative;overflow:hidden;padding:19px 20px;border-radius:17px;box-shadow:0 7px 24px #1b365b09}
.metric:after{content:"";position:absolute;right:-20px;top:-25px;width:82px;height:82px;border-radius:50%;background:#eaf1ff}
.metric span{position:relative;z-index:1;font-size:10px;font-weight:800;letter-spacing:.08em;color:#71819a}
.metric b{position:relative;z-index:1;font-size:clamp(22px,2.3vw,29px);letter-spacing:-.03em;color:#172a46}
.section-title{display:flex;align-items:center;gap:10px;margin:32px 0 13px;color:#243c60;font-size:15px;font-weight:850;letter-spacing:-.01em}
.section-title:before{content:"";width:4px;height:20px;border-radius:4px;background:#3567d8}
.exec,.dept{border-radius:17px;box-shadow:0 7px 24px #1b365b08}
.ceo{max-width:560px;padding:20px;margin-bottom:14px;background:linear-gradient(135deg,#fff,#f5f8ff);border:1px solid #cbd9f2}
.board{gap:12px}
.board .exec{padding:16px;transition:transform .18s,box-shadow .18s}
.board .exec:hover,.dept:hover{transform:translateY(-2px);box-shadow:0 12px 28px #1b365b12}
.depts{gap:14px}
.dept{padding:19px;transition:transform .18s,box-shadow .18s}
.dept h3{font-size:15px;color:#203451}
.dept .head{font-weight:800;color:#3567d8;letter-spacing:.04em}
.dept ul{line-height:1.8}
.kpi{margin-top:14px;padding-top:12px;font-weight:650}
#progress-label,#progress-value{color:#203451}
.progress-track{height:13px;background:#e9eef7;border:1px solid #e0e7f1}
.progress-fill{background:linear-gradient(90deg,#3567d8,#28a58a)}
#task-list .job-card{padding:15px 0}
.draft-preview{background:#f8faff;border-color:#e2e9f4}
.media-panel{padding:clamp(16px,2.5vw,24px);margin-bottom:8px}
.media-panel h3{color:#203451;font-size:17px;margin:0 0 7px}
.media-panel input[type=file],.media-grid input,.media-panel textarea,.media-panel select,#admin-token{background:#f8faff!important;border:1px solid #dce5f1!important;color:#203451!important;border-radius:11px!important}
.media-panel input[type=file]{padding:12px}
button{background:#285fc8;border-radius:11px;box-shadow:0 3px 9px #285fc81c;transition:transform .16s,box-shadow .16s}
button:hover:not(:disabled){transform:translateY(-1px);box-shadow:0 7px 15px #285fc82a}
button:disabled{cursor:not-allowed;box-shadow:none}
a{color:#285fc8;font-weight:700}
.notice{border:1px solid #dce5f1;background:#fff;color:#52647c;border-radius:15px;padding:18px;line-height:1.75}
footer{background:#fff;border-top:1px solid var(--line);padding:24px clamp(16px,4vw,42px)}
/* Navigation and task controls */
.top-nav{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.top-nav a{display:inline-flex;text-decoration:none;color:#52647c;font-size:12px;font-weight:750;padding:9px 11px;border-radius:9px}
.top-nav a:hover{background:#edf3ff;color:#285fc8}
.task-toolbar{display:flex;gap:9px;flex-wrap:wrap;margin:14px 0 6px}
.task-toolbar input,.task-toolbar select{min-width:0;flex:1;padding:10px 12px;border:1px solid #dce5f1;border-radius:10px;background:#f8faff;color:#203451}
.panel-hint{font-size:12px;color:#7b8ba1;margin:4px 0 10px}
@media(max-width:850px){.top-nav{width:100%;overflow-x:auto;flex-wrap:nowrap;padding-bottom:2px}.top-nav a{white-space:nowrap}.metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.depts{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:560px){header{align-items:flex-start;gap:10px}.top-nav{order:3}.hero{border-radius:17px;align-items:stretch}.hero>div:last-child{width:100%}.hero button{width:100%}.metrics{gap:9px}.metric{padding:14px}.board{grid-template-columns:repeat(2,minmax(0,1fr))}.depts{grid-template-columns:1fr}.section-title{margin-top:26px}}


/* BQI Studio workspace — AI Studio inspired shell */
:root{--studio-side:#f8faff;--studio-ink:#18243a;--studio-muted:#66758d;--studio-blue:#3567d8;--studio-line:#e2e8f2}
body{background:#f7f9fd;color:var(--studio-ink)}
header{margin-left:252px;padding:12px 26px;min-height:62px;background:#ffffffed;border-bottom:1px solid var(--studio-line);box-shadow:none}
header .brand{font-size:11px;letter-spacing:.12em}
header .top-nav{gap:4px}
header .top-nav a{padding:8px 10px;border-radius:18px}
main{margin-left:252px;margin-right:0;max-width:none;padding:26px clamp(18px,2.7vw,40px) 48px}
footer{margin-left:252px}
.studio-sidebar{position:fixed;z-index:40;left:0;top:0;bottom:0;width:252px;background:#f8faff;border-right:1px solid #e2e8f2;padding:18px 14px;display:flex;flex-direction:column;gap:18px;overflow-y:auto}
.studio-logo{display:flex;align-items:center;gap:11px;padding:4px 8px 18px;border-bottom:1px solid #e5eaf3}
.studio-mark{width:34px;height:34px;border-radius:12px;background:linear-gradient(145deg,#386bdc,#7259cf);display:grid;place-items:center;color:#fff;font-size:17px;font-weight:900;box-shadow:0 5px 12px #365fc52b}
.studio-logo b{font-size:14px;letter-spacing:.03em}.studio-logo small{display:block;color:#8090a7;font-size:10px;letter-spacing:.12em;margin-top:2px}
.studio-group{display:grid;gap:4px}
.studio-label{padding:5px 10px;color:#8a97aa;font-size:10px;font-weight:850;letter-spacing:.12em;text-transform:uppercase}
.studio-link{display:flex;align-items:center;gap:11px;text-decoration:none;color:#53627a;padding:10px 11px;border-radius:11px;font-size:12px;font-weight:700;transition:background .15s,color .15s}
.studio-link:hover,.studio-link.active{background:#eaf0ff;color:#2e5dc3}
.studio-link .glyph{width:20px;text-align:center;font-size:15px;color:#6e82a1}
.studio-link.active .glyph{color:#3567d8}
.studio-sidebar-bottom{margin-top:auto;border:1px solid #e2e8f2;border-radius:14px;background:#fff;padding:12px}
.studio-sidebar-bottom b{font-size:11px}.studio-sidebar-bottom p{margin:5px 0 0;color:#75839a;font-size:10px;line-height:1.6}
.studio-top-chip{border:1px solid #dce5f4;background:#f4f7fd;color:#526680;border-radius:20px;padding:6px 10px;font-size:10px;font-weight:800}
.hero{min-height:190px;padding:clamp(24px,3vw,38px);border-radius:20px}
.hero h1{font-size:clamp(30px,3.6vw,43px)}
.hero .muted{max-width:600px;line-height:1.7}
.hero button{border-radius:24px}
.metrics{margin-top:18px}
.metric{border:1px solid #e4eaf3;box-shadow:0 2px 8px #18345b08}
.section-title{font-size:14px;margin-top:30px}
.panel,.dept,.exec{box-shadow:0 2px 8px #18345b08}
@media(max-width:900px){
 .studio-sidebar{width:70px;padding:14px 8px;align-items:center}
 .studio-logo{padding:4px 0 16px;border:0}.studio-logo>div:last-child,.studio-label,.studio-link .nav-text,.studio-sidebar-bottom{display:none}
 .studio-link{width:48px;height:44px;justify-content:center;padding:8px}.studio-link .glyph{font-size:18px}
 header,main,footer{margin-left:70px}
 header{padding:10px 14px;flex-wrap:wrap}
 header .top-nav{order:3;width:100%}
}
@media(max-width:560px){
 .studio-sidebar{width:58px;padding:12px 5px}
 .studio-mark{width:32px;height:32px}
 .studio-link{width:44px;height:42px}
 header,main,footer{margin-left:58px}
 header{gap:7px}
 header .status{font-size:9px;padding:6px 8px}
 main{padding:16px 10px 32px}
 .hero{padding:20px 16px;min-height:0}
 .hero h1{font-size:27px}
 .metrics{gap:8px}
 .metric{padding:12px}
 .metric b{font-size:22px}
}


/* Premium BQI Studio visual system */
:root{
 --studio-navy:#111d35;--studio-deep:#0c162b;--studio-violet:#6657d9;
 --studio-sky:#6e9cff;--studio-canvas:#f3f6fc;--studio-card:#ffffff;
 --studio-border:#e5eaf3;--studio-shadow:0 14px 38px rgba(24,43,79,.07);
}
body{background:radial-gradient(ellipse at 82% 0%,#e8edff 0,transparent 34%),linear-gradient(180deg,#f5f7fc 0%,#f2f5fa 100%);letter-spacing:-.01em}
.studio-sidebar{
 background:linear-gradient(180deg,#111d35 0%,#172746 58%,#101b32 100%);
 border-right:1px solid #263958;color:#e8efff;padding:22px 14px 16px;
 box-shadow:12px 0 36px rgba(18,31,56,.08)
}
.studio-logo{border-bottom:1px solid #ffffff18}
.studio-logo b{color:#f4f7ff;font-size:15px}
.studio-logo small{color:#9aaccb}
.studio-mark{background:linear-gradient(145deg,#6e9cff,#8b6be8);box-shadow:0 8px 22px #597de955}
.studio-label{color:#8295b8;letter-spacing:.15em;font-size:9px;padding:8px 10px}
.studio-link{color:#bac8e1;font-size:12px;padding:11px 12px;border-radius:12px}
.studio-link .glyph{color:#8fa7d1}
.studio-link:hover{background:#ffffff12;color:#fff}
.studio-link.active{background:linear-gradient(100deg,#3159a9,#4a5ec2);color:#fff;box-shadow:0 7px 18px #0b153533}
.studio-link.active .glyph{color:#fff}
.studio-sidebar-bottom{background:#ffffff0b;border-color:#ffffff20;color:#e7edff}
.studio-sidebar-bottom b{color:#fff}.studio-sidebar-bottom p{color:#aebddb}
header{background:rgba(255,255,255,.82);backdrop-filter:blur(20px);border-color:#e4eaf4;min-height:72px}
header .brand{font-weight:900;color:#315fc1}
header .status{box-shadow:0 2px 8px #19345a0a}
main{padding-top:30px}
.hero{
 min-height:225px;position:relative;
 background:radial-gradient(circle at 78% 15%,#617eea55 0,transparent 30%),linear-gradient(115deg,#101d37 0%,#1c3768 52%,#405bb1 100%);
 border:1px solid #354f89;box-shadow:0 22px 55px rgba(23,47,94,.18);
}
.hero:before{content:"";position:absolute;inset:0;pointer-events:none;opacity:.22;
 background-image:linear-gradient(#ffffff10 1px,transparent 1px),linear-gradient(90deg,#ffffff10 1px,transparent 1px);
 background-size:34px 34px;mask-image:linear-gradient(90deg,#000,transparent 85%)}
.hero>*{position:relative;z-index:1}
.hero .brand{color:#9ebcff;font-size:10px;letter-spacing:.18em}
.hero h1{font-weight:850;letter-spacing:-.045em;text-shadow:0 3px 20px #07142a55}
.hero .muted{color:#d1def7;font-size:14px}
.hero button{padding:15px 22px;border-radius:13px;font-size:12px;letter-spacing:.02em}
.hero .sub{color:#b9c9e8}
.metrics{gap:15px;margin:20px 0 32px}
.metric{padding:20px;border-radius:18px;box-shadow:var(--studio-shadow);border-color:#e7ebf3;min-height:112px}
.metric:after{width:100px;height:100px;right:-30px;top:-35px;background:linear-gradient(145deg,#edf2ff,#f4efff)}
.metric span{font-size:10px;letter-spacing:.1em;color:#8190a7}
.metric b{font-size:30px;color:#172b4b}
.section-title{margin:36px 0 16px;font-size:15px;color:#203453}
.section-title:before{height:22px;width:4px;background:linear-gradient(180deg,#4e7be4,#8165d9)}
.exec,.dept,.panel{border-radius:18px;border-color:#e5eaf3;box-shadow:var(--studio-shadow)}
.ceo{background:linear-gradient(120deg,#fff 0%,#f2f6ff 100%);border-color:#d8e2f7;box-shadow:0 12px 32px #244b8d10}
.board{gap:14px}
.board .exec{padding:18px;min-height:132px;background:linear-gradient(145deg,#fff,#fbfcff)}
.board .exec .title{font-size:13px;color:#203454}
.board .exec small{font-size:11px;line-height:1.6}
.depts{gap:16px}
.dept{padding:21px;background:linear-gradient(145deg,#fff 0%,#fcfdff 100%);position:relative;overflow:hidden}
.dept:after{content:"";position:absolute;right:-35px;top:-40px;width:100px;height:100px;border-radius:50%;background:#eef3ff;pointer-events:none}
.dept h3{position:relative;z-index:1;font-size:16px}
.dept .head{position:relative;z-index:1;font-size:10px;letter-spacing:.08em}
.dept ul{font-size:12px;line-height:1.9}
.kpi{font-size:11px;color:#61728c}
.panel{padding:20px}
#task-list .job-card{border-bottom:1px solid #edf0f6}
.task-toolbar input,.task-toolbar select{background:#fff;border-color:#dfe6f1}
.draft-preview{box-shadow:0 5px 18px #18345b08}
.notice{box-shadow:var(--studio-shadow)}
button{font-size:12px;letter-spacing:.01em}
a{transition:color .15s ease}
footer{background:#f9faff}
@media(max-width:900px){
 .studio-sidebar{background:linear-gradient(180deg,#111d35,#172746)}
 .studio-logo{border:0}
}
@media(max-width:560px){
 main{padding-top:16px}
 .hero{min-height:0;padding:22px 18px}
 .hero h1{font-size:29px}
 .metric{min-height:100px}
 .metric b{font-size:25px}
 .board{gap:9px}
 .board .exec{padding:13px;min-height:118px}
 .dept{padding:17px}
}


/* BQI.P11 FUTURISTIC COMMAND CENTER — complete dark visual system */
:root{color-scheme:dark;--bg:#070b13;--panel:#0d1522;--panel2:#111d2e;--line:#20344d;--muted:#91a6c2;--cyan:#64e8ee;--blue:#6597ff;--violet:#a58bff;--green:#6de6ad;--amber:#ffd17a;--ink:#edf5ff}
html{scroll-behavior:smooth;scroll-padding-top:92px;background:var(--bg)}
body{background:radial-gradient(ellipse at 78% -12%,#173f61 0,transparent 34%),radial-gradient(ellipse at 6% 28%,#15264b55 0,transparent 32%),linear-gradient(145deg,#070b13,#091321 52%,#080d17);color:var(--ink);font-family:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;letter-spacing:.005em}
header{position:sticky;top:0;z-index:35;margin-left:260px;min-height:76px;padding:14px 28px;display:flex;align-items:center;justify-content:space-between;background:rgba(7,13,23,.86);backdrop-filter:blur(22px);border-bottom:1px solid #22364f;box-shadow:0 12px 36px #0004}
.header-identity{display:grid;gap:4px}.header-right{display:flex;align-items:center;gap:10px}.brand{color:var(--cyan);font-size:10px;font-weight:900;letter-spacing:.17em}.sub{color:#8298b5;font-size:10px;letter-spacing:.1em}
.status,.studio-top-chip{border:1px solid #2a4664;background:#0c1b2d;color:#b9d9f3;padding:8px 12px;border-radius:999px;font-size:9px;font-weight:850;letter-spacing:.08em}
main{margin-left:260px;margin-right:0;max-width:none;padding:28px clamp(18px,3vw,44px) 56px}
footer{margin-left:260px;background:#080f1a;border-top:1px solid var(--line);color:#7890ae}
.studio-sidebar{position:fixed;z-index:50;inset:0 auto 0 0;width:260px;padding:22px 15px 16px;display:flex;flex-direction:column;gap:22px;overflow:auto;background:linear-gradient(180deg,#0b1422 0%,#0b1728 56%,#09111d 100%);border-right:1px solid #203750;box-shadow:18px 0 50px #0005}
.studio-logo{display:flex;align-items:center;gap:12px;padding:3px 8px 20px;border-bottom:1px solid #233750}
.studio-mark{width:38px;height:38px;border-radius:13px;background:linear-gradient(145deg,#5be2e7,#5579ed 58%,#9d79ef);display:grid;place-items:center;color:#071321;font-size:19px;font-weight:1000;box-shadow:0 0 30px #5be2e733}
.studio-logo b{font-size:14px;letter-spacing:.1em;color:#f2f7ff}.studio-logo small{display:block;color:#7189a8;font-size:9px;letter-spacing:.16em;margin-top:3px}
.studio-group{display:grid;gap:5px}.studio-label{padding:5px 10px 7px;color:#6984a6;font-size:9px;font-weight:900;letter-spacing:.19em;text-transform:uppercase}
.studio-link{display:flex;align-items:center;gap:12px;text-decoration:none;color:#a8bad2;padding:11px 12px;border:1px solid transparent;border-radius:11px;font-size:11px;font-weight:750;transition:.18s ease}
.studio-link .glyph{width:19px;text-align:center;font-size:17px;color:#7e9bc3}.studio-link:hover{background:#14263b;color:#e9f6ff;border-color:#284664}.studio-link.active{background:linear-gradient(100deg,#14384a,#172c4c);border-color:#28647a;color:#8ef4f1;box-shadow:inset 3px 0 #64e8ee,0 8px 22px #0003}.studio-link.active .glyph{color:#64e8ee}
.studio-sidebar-bottom{margin-top:auto;border:1px solid #27445e;border-radius:13px;background:linear-gradient(135deg,#10253a,#101b2d);padding:13px;color:#d6e8f8}.studio-sidebar-bottom b{font-size:10px;letter-spacing:.1em}.studio-sidebar-bottom p{margin:6px 0 0;color:#849bb8;font-size:9px;line-height:1.65}
.hero{position:relative;overflow:hidden;min-height:248px;align-items:center;padding:clamp(24px,4vw,46px);border-radius:23px;border:1px solid #285276;background:radial-gradient(circle at 80% 35%,#39cde833,transparent 26%),radial-gradient(circle at 95% 110%,#8767ee44,transparent 34%),linear-gradient(112deg,#0b1b2d 0%,#102b4a 54%,#172c55 100%);box-shadow:0 22px 65px #0007;margin-bottom:24px}
.hero:before{content:"";position:absolute;inset:0;pointer-events:none;opacity:.18;background-image:linear-gradient(#8ac7ff18 1px,transparent 1px),linear-gradient(90deg,#8ac7ff18 1px,transparent 1px);background-size:34px 34px;mask-image:linear-gradient(90deg,#000,transparent 92%)}
.hero:after{content:"";position:absolute;width:300px;height:300px;right:7%;top:-190px;border:1px solid #8eeeff55;border-radius:50%;box-shadow:0 0 0 28px #6ce8ff0a,0 0 0 58px #6ce8ff08,0 0 65px #6ce8ff12;pointer-events:none}
.hero>*{position:relative;z-index:1}.hero h1{font-size:clamp(30px,4.2vw,52px);font-weight:900;letter-spacing:-.045em;color:#f2f8ff;margin:13px 0}.hero .brand{color:#79f1ed}.hero .muted{color:#b5cbe4;max-width:660px;line-height:1.8}.hero .sub{color:#91b2d4}.hero button{background:linear-gradient(100deg,#6ae8e4,#7c9dff);color:#081426;border:0;border-radius:12px;padding:15px 22px;font-weight:950;box-shadow:0 10px 30px #3bbbc933}
.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:13px;margin:20px 0 32px}
.metric,.panel,.dept,.exec,.workspace-panel{background:linear-gradient(145deg,#101c2b,#0b1420);border:1px solid #213a54;border-radius:16px;box-shadow:0 12px 34px #0003}
.metric{position:relative;overflow:hidden;padding:19px 20px;min-height:116px}.metric:after{content:"";position:absolute;right:-26px;top:-32px;width:104px;height:104px;border-radius:50%;background:radial-gradient(circle,#4bcbd01c,transparent 70%);border:1px solid #5bcad01a}
.metric span{position:relative;z-index:1;color:#8ca4c1;font-size:9px;font-weight:900;letter-spacing:.15em}.metric b{position:relative;z-index:1;display:block;font-size:29px;letter-spacing:-.04em;color:#f1f8ff;margin-top:8px}
.section-title{display:flex;align-items:center;gap:12px;margin:34px 0 14px;color:#83e9ed;font-size:11px;font-weight:950;letter-spacing:.15em;text-transform:uppercase}.section-title:before{content:"";height:21px;width:3px;border-radius:4px;background:linear-gradient(#64e8ee,#8b85ff);box-shadow:0 0 15px #64e8ee77}
.ceo{max-width:620px;margin:0 auto 15px;padding:20px;background:linear-gradient(135deg,#10283a,#111c32);border:1px solid #34798b;box-shadow:0 0 35px #3bcad015}.board{gap:12px}.board .exec{padding:17px;min-height:125px;transition:.18s}.board .exec:hover,.dept:hover,.data-card:hover{transform:translateY(-2px);border-color:#39718d;box-shadow:0 16px 35px #0005}.exec .title,.dept h3{color:#eaf4ff}.exec small,.dept ul,.muted,.kpi{color:#8fa4be}.depts{gap:13px}.dept{padding:19px;transition:.18s}.dept .head{color:#68dfe4;font-weight:850;letter-spacing:.06em}.dept ul{line-height:1.9}.kpi{border-color:#263d55}
.notice{border:1px solid #695637;background:#201a12;color:#e9d6ae;border-radius:14px;padding:17px;line-height:1.8}
button{background:linear-gradient(105deg,#2878aa,#4e70d8);color:#f7fbff;border:1px solid #4386b4;border-radius:10px;padding:11px 16px;font-size:10px;font-weight:900;letter-spacing:.06em;cursor:pointer;transition:.18s}
button:hover:not(:disabled){transform:translateY(-1px);filter:brightness(1.12);box-shadow:0 8px 24px #3e8bd633}button:disabled{opacity:.45;cursor:not-allowed;filter:grayscale(.5)}
input,select,textarea{background:#0a1421!important;color:#eaf4ff!important;border:1px solid #29425d!important;border-radius:10px!important}input::placeholder,textarea::placeholder{color:#6e85a2}
a{color:#75dfe7}.progress-track{height:12px;background:#15283b;border:1px solid #2a4159}.progress-fill{background:linear-gradient(90deg,#42d7db,#668fff,#a48aff)}
.task-toolbar input,.task-toolbar select{background:#0b1625!important;color:#dcecff!important;border-color:#29415c!important}
.job-card{border-color:#263e58!important}.draft-preview{background:#101d2c!important;border-color:#29425d!important;color:#e4f1ff}.draft-preview .muted{color:#91a7c0}
.media-panel{padding:clamp(17px,2.5vw,25px);margin-bottom:10px}.media-panel h3{color:#eaf5ff}.media-panel p{line-height:1.8}.media-panel input[type=file]{background:#0b1625;border-color:#29425d;color:#a8c0d9}.media-grid input{background:#0b1625!important}
.workspace-panel{padding:clamp(17px,2.6vw,26px);margin:0 0 16px;min-height:130px}.panel-heading{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;margin-bottom:18px}.panel-heading h2{font-size:21px;letter-spacing:-.03em;margin:6px 0;color:#f0f7ff}.panel-heading p{margin:0;font-size:12px;line-height:1.7}.eyebrow{font-size:9px;font-weight:950;letter-spacing:.16em;color:#68e2e8}.panel-icon{width:43px;height:43px;display:grid;place-items:center;border-radius:13px;background:#102c3e;border:1px solid #2b6171;color:#6debf0;font-size:21px}
.data-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.data-card{background:linear-gradient(145deg,#122238,#0c1726);border:1px solid #29415d;border-radius:13px;padding:16px;min-width:0;transition:.18s}.data-label{display:block;color:#7896b7;font-size:9px;font-weight:900;letter-spacing:.14em;margin-bottom:9px}.data-card b{display:block;color:#eaf5ff;font-size:17px;overflow-wrap:anywhere}.data-card small{display:block;color:#8ba2bd;font-size:10px;line-height:1.7;margin-top:7px}.editorial-list{display:grid;gap:10px}.editorial-list .draft-preview{margin:0}
#research,#editorial,#analytics,#settings{scroll-margin-top:100px}
#operations .task-toolbar{margin-top:17px}
#task-list{margin-top:8px}
#admin-token{max-width:300px}
details summary{color:#9cc5e8;cursor:pointer}
footer{padding:22px 28px;font-size:10px;letter-spacing:.04em}
@media(max-width:1000px){.studio-sidebar{width:76px;padding:17px 9px;align-items:center}.studio-logo{padding:3px 0 17px;border:0}.studio-logo>div:last-child,.studio-label,.studio-link .nav-text,.studio-sidebar-bottom{display:none}.studio-link{width:50px;height:46px;justify-content:center;padding:8px}.studio-link .glyph{font-size:19px}header,main,footer{margin-left:76px}header{padding:12px 17px}.metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.depts{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:600px){.studio-sidebar{width:58px;padding:13px 5px;gap:14px}.studio-mark{width:34px;height:34px}.studio-link{width:44px;height:42px}header,main,footer{margin-left:58px}header{min-height:62px;padding:10px;gap:8px;align-items:flex-start;flex-direction:column}.header-right{width:100%;justify-content:space-between}.studio-top-chip{font-size:8px;padding:6px 8px}.status{font-size:8px;padding:6px 8px}main{padding:15px 10px 32px}.hero{min-height:0;padding:22px 16px;border-radius:16px;align-items:stretch;flex-direction:column}.hero h1{font-size:29px}.hero>div:last-child{width:100%}.hero button{width:100%}.metrics{gap:8px}.metric{padding:13px;min-height:98px}.metric span{font-size:8px}.metric b{font-size:22px}.board{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.board .exec{padding:12px;min-height:116px}.depts{grid-template-columns:1fr}.dept{padding:16px}.data-grid{grid-template-columns:1fr}.panel-heading h2{font-size:18px}.workspace-panel{padding:15px}.section-title{font-size:10px;margin:27px 0 12px}footer{padding:17px 10px}}


.readiness-summary{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:14px 0;padding:13px 15px;border:1px solid #29445f;border-radius:13px;background:#0c1928}
.readiness-summary b{font-size:13px;letter-spacing:.04em}.readiness-summary small{color:#8fa6c2}
.readiness-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:12px 0}
.readiness-card{min-width:0;padding:13px;border:1px solid #223c55;border-radius:12px;background:linear-gradient(145deg,#101e2d,#0b1522)}
.readiness-card b{display:block;margin:7px 0 5px;font-size:12px;color:#edf6ff}.readiness-card small{display:block;color:#91a6c2;font-size:11px;line-height:1.55}
.readiness-state{display:inline-flex;border-radius:20px;padding:4px 8px;font-size:9px;font-weight:900;letter-spacing:.08em}
.readiness-state.ready{color:#8cf0bd;background:#103427;border:1px solid #24694c}.readiness-state.warning{color:#ffdc91;background:#382b13;border:1px solid #765a25}.readiness-state.blocked{color:#ffaaa9;background:#391d24;border:1px solid #77343c}
.readiness-foot{color:#8299b5;font-size:10px;margin-top:10px;line-height:1.6}
.ai-writer{margin-top:14px;padding:16px;border:1px solid #29445f;border-radius:14px;background:linear-gradient(145deg,#101c2b,#0b1420)}
.ai-writer h3{margin:0 0 6px;color:#8cecf0;font-size:14px}
.ai-writer p{color:#91a6c2;font-size:11px;line-height:1.6}
.ai-writer label{display:block;margin:10px 0 5px;color:#b9cbe0;font-size:11px;font-weight:750}
.ai-writer input,.ai-writer textarea{width:100%;padding:11px;border:1px solid #29445f;border-radius:10px;background:#091321;color:#edf5ff}
.ai-writer textarea{min-height:90px;resize:vertical}
.ai-writer .ai-writer-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.ai-writer .ai-state{margin-top:10px;padding:10px;border-radius:9px;background:#0b1928;color:#a9c2dc;font-size:11px}
.ai-writer button{margin-top:12px}
@media(max-width:560px){.ai-writer .ai-writer-grid{grid-template-columns:1fr}}

@media(max-width:760px){.readiness-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:480px){.readiness-grid{grid-template-columns:1fr}}
</style></head><body>
<aside class="studio-sidebar" aria-label="BQI.P11 Command Center">
 <div class="studio-logo"><div class="studio-mark">B</div><div><b>BQI.P11</b><small>COMMAND CENTER</small></div></div>
 <div class="studio-group"><div class="studio-label">Điều hành</div>
 <a class="studio-link active" data-view="overview" href="#overview"><span class="glyph">◈</span><span class="nav-text">Trung tâm chỉ huy</span></a>
 <a class="studio-link" data-view="organization" href="#organization"><span class="glyph">⌘</span><span class="nav-text">Cơ cấu tổ chức</span></a>
 <a class="studio-link" data-view="operations" href="#operations"><span class="glyph">◷</span><span class="nav-text">Tác vụ & tiến độ</span></a></div>
 <div class="studio-group"><div class="studio-label">Nghiên cứu & sáng tạo</div>
 <a class="studio-link" data-view="research" href="#research"><span class="glyph">⌁</span><span class="nav-text">Trung tâm xu hướng</span></a>
 <a class="studio-link" data-view="editorial" href="#editorial"><span class="glyph">▤</span><span class="nav-text">Biên tập & kịch bản</span></a>
 <a class="studio-link" data-view="production" href="#studio"><span class="glyph">▣</span><span class="nav-text">Video Production</span></a>
 <a class="studio-link" data-view="voice" href="#voice"><span class="glyph">♫</span><span class="nav-text">Voice & Subtitle</span></a></div>
 <div class="studio-group"><div class="studio-label">Phân phối & quản trị</div>
 <a class="studio-link" data-view="publishing" href="#account"><span class="glyph">↗</span><span class="nav-text">TikTok Publishing</span></a>
 <a class="studio-link" data-view="analytics" href="#analytics"><span class="glyph">▥</span><span class="nav-text">Analytics & Finance</span></a>
 <a class="studio-link" data-view="settings" href="#settings"><span class="glyph">⚙</span><span class="nav-text">System Settings</span></a></div>
 <div class="studio-sidebar-bottom"><b>◉ BQI OPERATIONS</b><p>Chế độ riêng tư · Không tự đăng công khai · Không tự phát sinh chi phí.</p></div>
</aside>
<header><div class="header-identity"><div class="brand">BQI.P11 / AUTONOMOUS MEDIA CORPORATION</div><div class="sub">EXECUTIVE COMMAND INTERFACE · VIETNAM</div></div><div class="header-right"><span class="studio-top-chip">FREE-FIRST INFRASTRUCTURE</span><div class="status" id="connection-status">ĐANG KIỂM TRA KẾT NỐI</div></div></header>
<main><section class="hero" id="overview"><div><div class="brand">EXECUTIVE OPERATIONS</div><h1>Autonomous Media<br>Corporation</h1><div class="muted">Một công ty truyền thông AI với cơ cấu lãnh đạo, phòng ban, nhiệm vụ và KPI độc lập.</div></div><div><button id="run-all" onclick="runCompany()">▶ CHẠY TOÀN BỘ</button><div class="sub">Một lần chạm để chạy quy trình miễn phí</div></div></section>
<section class="metrics" id="metrics"></section>
<div class="section-title" id="organization">01 / Ban điều hành</div><div class="exec ceo" id="ceo"></div><div class="board" id="board"></div>
<div class="section-title">02 / Departments & Teams</div><div class="depts" id="departments"></div>
<div class="section-title" id="operations">03 / Trung tâm vận hành</div><section class="exec" style="min-height:0">
<div class="progress-line"><span id="progress-label">Chưa có phiên chạy</span><span id="progress-value">0%</span></div>
<div class="progress-track"><div class="progress-fill" id="progress-fill"></div></div>
<p id="progress-detail" class="muted">Ấn “Chạy toàn bộ” để kiểm tra hệ thống, nghiên cứu xu hướng và tạo bản thảo.</p>
<div class="task-toolbar"><input id="task-search" type="search" placeholder="Tìm tác vụ theo tên…" oninput="refreshOps()"><select id="task-filter" onchange="refreshOps()"><option value="all">Tất cả trạng thái</option><option value="queued">Đang chờ</option><option value="running">Đang xử lý</option><option value="completed">Hoàn thành</option><option value="failed">Thất bại</option></select></div><div class="panel-hint">Lọc danh sách theo tên hoặc trạng thái. Dữ liệu lấy từ hàng đợi tác vụ.</div><div id="task-list"></div>
<details style="margin-top:16px"><summary class="muted">Cài đặt kết nối quản trị (chỉ cần thiết lập một lần)</summary>
<p class="muted">Mã quản trị được giữ trong phiên trình duyệt này; không cần nhập lại khi chạy các lần tiếp theo trong cùng phiên.</p>
<div style="display:flex;gap:8px;flex-wrap:wrap"><input id="admin-token" type="password" autocomplete="current-password" placeholder="Mã quản trị BQI"><button onclick="saveAccess()">LƯU KẾT NỐI</button></div><p id="setup-message" class="muted"></p></details>
</section>
<div class="section-title" id="studio">04 / Studio sản xuất video</div>
<section class="exec media-panel">
 <h3>Ghép video từ tư liệu đầu vào</h3>
 <p class="muted">Chọn 1–8 video MP4, tối đa 120 MB tổng cộng, và một tệp thuyết minh WAV tối đa 15 MB. Hệ thống ghép thành MP4 dọc 1080×1920. Không yêu cầu giấy tờ quyền ở bước dựng; bản dựng vẫn là bản nháp riêng tư và không tự cấp quyền đăng lại.</p>
 <label for="pipeline-topic">Chủ đề video</label><input id="pipeline-topic" type="text" maxlength="300" placeholder="Nhập chủ đề nội dung..." style="width:100%;padding:11px;border:1px solid var(--line);border-radius:10px;background:var(--panel);color:inherit">
 <label for="media-videos">Các đoạn video MP4 (1–8 tệp)</label><input id="media-videos" type="file" accept="video/mp4" multiple>
 <label for="media-audio">Tệp thuyết minh WAV (nếu không dùng Piper)</label><input id="media-audio" type="file" accept="audio/wav" onchange="generatedAudioAssetId='';sessionStorage.removeItem('bqi_generated_audio_asset_id')">
 <details class="notice" style="margin:12px 0"><summary><b>Hồ sơ quyền sử dụng tư liệu (bắt buộc trước khi CQO duyệt)</b></summary>
 <p class="muted">Ghi thông tin từ giấy phép/hợp đồng thực tế. Việc điền biểu mẫu không tự cấp quyền; người có thẩm quyền vẫn phải xác minh.</p>
 <label>Chủ sở hữu quyền <input id="rights-owner" maxlength="300" placeholder="Tên chủ sở hữu / đơn vị cấp phép"></label>
 <label>Phạm vi giấy phép <input id="rights-scope" maxlength="500" placeholder="Nội dung, nền tảng, thời hạn được phép"></label>
 <label>Quyền sử dụng thương mại <input id="rights-commercial" maxlength="500" placeholder="Điều khoản / mục được cấp phép"></label>
 <label>Quyền biên tập, lồng tiếng, phái sinh <input id="rights-derivative" maxlength="500" placeholder="Điều khoản cho phép chỉnh sửa / lồng tiếng"></label>
 <label>Lãnh thổ được phép <input id="rights-territory" maxlength="200" placeholder="Ví dụ: Việt Nam / toàn cầu"></label>
 <label>Bằng chứng giấy phép / hợp đồng <input id="rights-proof" maxlength="1000" placeholder="URL HTTPS hoặc mã hồ sơ có thể đối chiếu"></label>
 </details>
 <progress id="media-upload-progress" class="upload-progress" max="100" value="0"></progress>
 <button id="render-media" onclick="runMediaRender()">▶ GHÉP VIDEO</button>
 <p id="media-message" class="muted">Chưa có tác vụ sản xuất video.</p>
 <div id="media-job-status"></div><div id="media-preview" style="margin-top:14px"></div><div id="media-history"></div>
</section>
<div class="section-title" id="voice">05 / Vietnamese Voice Studio</div>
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
 <p class="muted">Khi WAV tạo xong, có thể chuyển thẳng sang dây chuyền dựng video mà không cần tải tệp về máy.</p>
</section>
<div class="section-title" id="account">06 / Kết nối TikTok</div>
<section class="exec media-panel">
 <h3>Kết nối tài khoản TikTok</h3>
 <p id="tiktok-status" class="muted">Đang kiểm tra kết nối…</p>
 <p id="tiktok-setup-note" class="muted">Đang kiểm tra cấu hình Developer App…</p>
 <button id="tiktok-connect" onclick="connectTikTok()" disabled>↗ KẾT NỐI TIKTOK</button>
 <p class="muted">Chế độ ban đầu chỉ tải video lên hộp thư TikTok dưới dạng bản nháp. Không tự đăng công khai. Quyền đăng trực tiếp cần được TikTok phê duyệt riêng.</p>
 <p><a href="https://developers.tiktok.com/" target="_blank" rel="noopener noreferrer">Mở TikTok for Developers</a> · Thêm sản phẩm Content Posting API và đăng ký đúng Redirect URI hiển thị ở trên.</p>
 <hr><h4>Gửi video đã qua CQO lên TikTok dưới dạng bản nháp</h4>
 <label for="tiktok-render-job">Video MP4 đã dựng</label>
 <select id="tiktok-render-job" onchange="refreshTikTokUploadOptions()" style="width:100%;padding:11px;border:1px solid var(--line);border-radius:10px;background:var(--panel);color:inherit"><option value="">Chọn video MP4 đã dựng…</option></select>
 <div class="notice" style="margin:12px 0"><b>Phiếu kiểm định CQO</b><p>Chỉ xác nhận các mục đã được người có thẩm quyền kiểm tra thực tế. Không đánh dấu đạt nếu chưa xác minh nguồn, âm thanh, quyền sử dụng thương mại và tệp xuất.</p>
 <label><input id="cqo-fact" type="checkbox"> Đã kiểm chứng nội dung và dữ kiện</label>
 <label>URL nguồn đã kiểm chứng <input id="cqo-sources" type="text" placeholder="https://..." style="width:100%;padding:10px;border:1px solid var(--line);border-radius:9px"></label>
 <label><input id="cqo-audio" type="checkbox"> Đã nghe và kiểm tra âm thanh</label>
 <label><input id="cqo-rights" type="checkbox"> Đã xác minh quyền sử dụng tư liệu, lồng tiếng và mục đích thương mại</label>
 <label><input id="cqo-export" type="checkbox"> Đã mở và kiểm tra tệp MP4 xuất cuối</label>
 <button type="button" onclick="createCQOReview()">TẠO PHIẾU KIỂM ĐỊNH</button><p id="cqo-review-status" class="muted">CQO chỉ đạt khi tất cả điều kiện và tệp MP4 thực tế được xác minh.</p></div>
 <label for="tiktok-quality-job">Kết quả kiểm định CQO</label>
 <select id="tiktok-quality-job" onchange="updateTikTokUploadButton()" style="width:100%;padding:11px;border:1px solid var(--line);border-radius:10px;background:var(--panel);color:inherit"><option value="">Chọn kiểm định CQO đạt…</option></select>
 <button id="tiktok-upload" onclick="uploadTikTokDraft()" disabled>↗ GỬI LÊN TIKTOK DẠNG BẢN NHÁP</button>
 <p id="tiktok-upload-job-status" class="muted">Chỉ gửi sau khi xác nhận. Không tự đăng công khai.</p>
 <button id="tiktok-upload-refresh" onclick="refreshTikTokUploadStatus()" disabled>CẬP NHẬT TRẠNG THÁI UPLOAD</button>
 <p class="muted">Yêu cầu video MP4 đã render, CQO đạt, tài khoản được cấp quyền video.upload và xác nhận riêng cho từng lần gửi. Sau đó mở Hộp thư TikTok để tự hoàn tất bản nháp.</p>
</section><div class="section-title" id="research">07 / Trung tâm nghiên cứu xu hướng</div>
<section class="workspace-panel" id="research-panel">
 <div class="panel-heading"><div><span class="eyebrow">CRO · MARKET INTELLIGENCE</span><h2>Trend Intelligence</h2><p class="muted">Theo dõi tín hiệu nghiên cứu, nguồn tham khảo và trạng thái kiểm chứng.</p></div><span class="panel-icon">⌁</span></div>
 <div id="research-content" class="data-grid"><article class="data-card"><span class="data-label">TRẠNG THÁI</span><b>Chưa có dữ liệu phiên</b><small>Chạy quy trình công ty để cập nhật.</small></article></div>
</section>
<div class="section-title" id="editorial">08 / Editorial Command</div>
<section class="workspace-panel">
 <div class="panel-heading"><div><span class="eyebrow">CCO · CONTENT STRATEGY</span><h2>Editorial Pipeline</h2><p class="muted">Bản thảo video ngắn và dài, nguồn, trạng thái fact-check và hồ sơ xuất.</p></div><span class="panel-icon">▤</span></div>
 <div id="editorial-content" class="editorial-list"><p class="muted">Chưa có bản thảo trong dữ liệu tác vụ.</p></div>
 <div class="ai-writer">
  <h3>CCO AI SCRIPT STUDIO · KỊCH BẢN NGẮN & DÀI</h3>
  <p>Tạo bản thảo tiếng Việt có cấu trúc cảnh, lời dẫn và nguồn. Chỉ dùng dữ kiện bạn cung cấp; mọi bản thảo vẫn phải được người duyệt kiểm chứng và duyệt quyền tư liệu.</p>
  <p class="readiness-foot">Kiểm tra quyền Free Tier của đúng dự án AI Studio trước khi bật: <a href="https://aistudio.google.com/rate-limit?timeRange=last-28-days" target="_blank" rel="noopener noreferrer">Xem hạn mức & trạng thái dự án</a> · <a href="https://aistudio.google.com/docs/pricing" target="_blank" rel="noopener noreferrer">Bảng giá chính thức</a>. Gemini 3.8 Flash Standard có mức token miễn phí theo bảng giá, nhưng quyền Free Tier vẫn phụ thuộc trạng thái tài khoản/dự án; không bật nếu trang Rate Limits báo unavailable hoặc cần Billing. Lưu ý: Google có thể sử dụng dữ liệu gửi/nhận ở Free Tier để cải thiện sản phẩm; không nhập dữ liệu cá nhân, bí mật kinh doanh hoặc tài liệu chưa được phép chia sẻ. Google Search Grounding không nằm trong Free Tier; BQI.P11 không bật tính năng này trong luồng tạo kịch bản.</p>
  <label for="ai-script-topic">Chủ đề</label><input id="ai-script-topic" maxlength="240" placeholder="Ví dụ: chủ đề phim / tiểu phẩm cần biên tập">
  <div class="ai-writer-grid">
   <div><label for="ai-script-facts">Dữ kiện đã kiểm chứng · mỗi dòng một ý</label><textarea id="ai-script-facts" placeholder="Chỉ nhập thông tin đã kiểm chứng..."></textarea></div>
   <div><label for="ai-script-sources">URL nguồn · mỗi dòng một URL</label><textarea id="ai-script-sources" placeholder="https://nguon-chinh-thuc.example/..."></textarea></div>
  </div>
  <button id="ai-script-run" onclick="runAIContentBrief()" disabled>✦ TẠO BẢN THẢO BẰNG AI</button>
  <div id="ai-script-state" class="ai-state">Đang kiểm tra trạng thái AI và xác nhận Free Tier…</div>
 </div>
</section>
<div class="section-title" id="analytics">09 / Analytics & Finance</div>
<section class="workspace-panel">
 <div class="panel-heading"><div><span class="eyebrow">CMO · CFO · PERFORMANCE</span><h2>Performance Observatory</h2><p class="muted">Chỉ hiển thị số liệu từ nguồn đã kết nối và xác thực.</p></div><span class="panel-icon">▥</span></div>
 <div id="analytics-content" class="data-grid"><article class="data-card"><span class="data-label">DOANH THU</span><b>Chưa có dữ liệu</b><small>Chưa kết nối nguồn doanh thu.</small></article></div>
</section>
<div class="section-title" id="settings">10 / System Administration</div>
<section class="workspace-panel">
 <div class="panel-heading"><div><span class="eyebrow">CTO · SECURITY · INFRASTRUCTURE</span><h2>System Health & Configuration</h2><p class="muted">Tình trạng cơ sở dữ liệu, scheduler, AI provider và runtime. Không hiển thị bí mật.</p></div><span class="panel-icon">⚙</span></div>
 <div id="system-content" class="data-grid"><article class="data-card"><span class="data-label">SYSTEM</span><b>Đang tải trạng thái</b></article></div>
 <h3 style="margin:22px 0 6px;color:#8cecf0;font-size:12px;letter-spacing:.12em">OPERATIONAL READINESS · KIỂM TRA SẴN SÀNG</h3>
 <div id="readiness-content"><p class="muted">Đăng nhập quản trị để xem kiểm tra readiness.</p></div>
</section>
<div class="notice"><b>Operational truth:</b> Đây là bảng điều hành và sơ đồ tổ chức đã khởi tạo. Bộ lập lịch hằng ngày đang tự đưa System audit, Department report và CRO → CCO tạo bản thảo từ tín hiệu xu hướng vào hàng đợi (không gọi AI, không phát sinh chi phí AI). Các AI Agent chuyên môn, nghiên cứu xu hướng, sản xuất video, kết nối TikTok và doanh thu chưa được xác minh/kết nối. Không hiển thị số liệu giả.</div>
</main><footer>BQI.P11 • Private business system • No automatic public publishing • No unapproved spending<br><a href="/privacy-policy">Privacy Policy</a> · <a href="/terms-of-service">Terms of Service</a> · <a href="mailto:quatbqi.p11@gmail.com">Contact</a></footer>
<script>
let sessionToken=sessionStorage.getItem('bqi_admin_token')||'';
let activeBatch=JSON.parse(sessionStorage.getItem('bqi_active_batch')||'[]');
let activeBatchId=sessionStorage.getItem('bqi_active_batch_id')||'';
let mediaJobId=sessionStorage.getItem('bqi_media_job_id')||'';
let ttsJobId=sessionStorage.getItem('bqi_tts_job_id')||'';
let generatedAudioAssetId=sessionStorage.getItem('bqi_generated_audio_asset_id')||'';
let tiktokUploadJobId=sessionStorage.getItem('bqi_tiktok_upload_job_id')||'';
let latestJobs=[];let tiktokConnected=false;
let mediaPreviewUrl='';let mediaPreviewJob='';
const taskNames={ai_content_brief:'AI viết kịch bản ngắn & dài',tiktok_upload_draft:'Gửi bản nháp TikTok',tts_render_piper:'Tạo thuyết minh Piper',tts_render_vieneu:'Tạo thuyết minh VieNeu',system_audit:'Kiểm tra hệ thống',trend_to_editorial:'Nghiên cứu xu hướng và tạo bản thảo',department_report:'Báo cáo phòng ban',video_render:'Ghép video và thuyết minh'};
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
 const subtitleActions=jobId?'<p><button onclick="downloadSubtitle(\''+safeText(jobId)+'\',\'short\','+draftIndex+')">TẢI PHỤ ĐỀ NGẮN SRT</button> <button onclick="downloadSubtitle(\''+safeText(jobId)+'\',\'long\','+draftIndex+')">TẢI PHỤ ĐỀ DÀI SRT</button> <button onclick="downloadEditorialBundle(\''+safeText(jobId)+'\','+draftIndex+')">TẢI TRỌN BỘ HỒ SƠ ZIP</button></p>':'';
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
 if(clips.length<1||clips.length>8){message.textContent='Cần chọn từ 1 đến 8 video MP4.';return}
 if(!audio&&!generatedAudioAssetId){message.textContent='Hãy tạo giọng đọc Piper hoặc chọn một tệp WAV.';return}
 if(audio&&audio.type!=='audio/wav'){message.textContent='Chỉ chấp nhận tệp thuyết minh WAV.';return}
 if(clips.some(x=>x.type!=='video/mp4')){message.textContent='Chỉ chấp nhận video MP4.';return}
 if(clips.reduce((sum,x)=>sum+x.size,0)>120*1024*1024||clips.some(x=>x.size>50*1024*1024)||(audio&&audio.size>15*1024*1024)){message.textContent='Vượt giới hạn dung lượng: video tổng 120 MB, mỗi clip 50 MB, WAV 15 MB.';return}
 button.disabled=true;
 try{
  const progress=document.getElementById('media-upload-progress');progress.value=0;
  const ids=[];
  for(let i=0;i<clips.length;i++){
   message.textContent='Đang tải video '+(i+1)+'/'+clips.length+'…';
   const data=await uploadMediaAsset('/api/assets/video',clips[i],'video/mp4','Video '+(i+1)+'/'+clips.length+' đang tải');ids.push(data.asset_id);
  }
  progress.value=0;
  let audioData;
  if(generatedAudioAssetId){message.textContent='Đang sử dụng giọng đọc Piper đã tạo…';audioData={asset_id:generatedAudioAssetId};}
  else{message.textContent='Đang tải tệp thuyết minh…';audioData=await uploadMediaAsset('/api/assets/audio',audio,'audio/wav','Thuyết minh đang tải');}
  progress.value=100;
  const topic=document.getElementById('pipeline-topic').value.trim();
  if(!topic)throw new Error('Vui lòng nhập chủ đề video trước khi chạy dây chuyền.');
  message.textContent='Đang đưa tác vụ sản xuất nội dung qua CCO → dựng MP4 → CQO vào hàng đợi…';
  const jobResponse=await fetch('/api/jobs',{method:'POST',headers:{'Authorization':'Bearer '+sessionToken,'Content-Type':'application/json'},body:JSON.stringify({kind:'content_pipeline',payload:{topic,video_asset_ids:ids,audio_asset_id:audioData.asset_id,rights_evidence:{rights_owner:document.getElementById('rights-owner').value.trim(),license_scope:document.getElementById('rights-scope').value.trim(),commercial_use:document.getElementById('rights-commercial').value.trim(),derivative_use:document.getElementById('rights-derivative').value.trim(),territory:document.getElementById('rights-territory').value.trim(),proof_reference:document.getElementById('rights-proof').value.trim()}}})});
  const job=await jobResponse.json();if(!jobResponse.ok)throw new Error(job.error||'content_pipeline_enqueue_failed');
  mediaJobId=job.id;sessionStorage.setItem('bqi_media_job_id',mediaJobId);
  message.textContent='Đã nhận dây chuyền '+mediaJobId+'. Hệ thống đang tạo brief, dựng MP4 và chạy CQO; xuất bản vẫn bị khóa.';
  await refreshOps();
 }catch(e){message.textContent='Không thể tạo video: '+e.message}
 finally{button.disabled=false}
}
async function downloadEditorialBundle(jobId,draftIndex){
 if(!sessionToken){document.getElementById('connection-status').textContent='CẦN ĐĂNG NHẬP';return}
 const response=await fetch('/api/jobs/'+encodeURIComponent(jobId)+'/bundle?draft='+encodeURIComponent(draftIndex),{headers:{'Authorization':'Bearer '+sessionToken}});
 if(!response.ok){document.getElementById('progress-detail').textContent='Chưa xuất được bộ hồ sơ: '+response.status;return}
 const blob=await response.blob(),url=URL.createObjectURL(blob),link=document.createElement('a');
 link.href=url;link.download='bqi-p11-editorial-'+jobId+'.zip';document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);
}
async function downloadSubtitle(jobId,formatKey,draftIndex){
 if(!sessionToken){document.getElementById('connection-status').textContent='CẦN ĐĂNG NHẬP';return}
 const query=new URLSearchParams({format:formatKey,draft:String(draftIndex)});
 const response=await fetch('/api/jobs/'+encodeURIComponent(jobId)+'/subtitles?'+query.toString(),{headers:{'Authorization':'Bearer '+sessionToken}});
 if(!response.ok){document.getElementById('progress-detail').textContent='Chưa xuất được phụ đề: '+response.status;return}
 const blob=await response.blob(),url=URL.createObjectURL(blob),link=document.createElement('a');
 link.href=url;link.download='bqi-p11-'+jobId+'-'+formatKey+'.srt';document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);
}
async function previewMediaVideo(jobId){
 const host=document.getElementById('media-preview');host.innerHTML='<p class="muted">Đang tải bản xem trước…</p>';
 try{
  const response=await fetch('/api/jobs/'+encodeURIComponent(jobId)+'/video',{headers:{'Authorization':'Bearer '+sessionToken}});
  if(!response.ok)throw new Error('Không tải được video xem trước ('+response.status+').');
  const blob=await response.blob();
  if(mediaPreviewUrl)URL.revokeObjectURL(mediaPreviewUrl);
  mediaPreviewUrl=URL.createObjectURL(blob);mediaPreviewJob=jobId;
  host.innerHTML='<h4>Video đã hoàn thành · Xem trực tiếp</h4><video controls playsinline preload="metadata" style="width:min(100%,420px);max-height:70vh;background:#000;border-radius:12px" src="'+mediaPreviewUrl+'"></video><p class="muted">Bản dựng riêng tư · chưa đăng TikTok.</p>';
 }catch(e){host.textContent=e.message;mediaPreviewJob=''}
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
 generatedAudioAssetId='';sessionStorage.removeItem('bqi_generated_audio_asset_id');
 button.disabled=true;message.textContent='Đang gửi tác vụ tổng hợp giọng đọc…';
 try{
  const response=await fetch('/api/jobs',{method:'POST',headers:{'Authorization':'Bearer '+sessionToken,'Content-Type':'application/json'},body:JSON.stringify({kind:'tts_render_piper',payload:{text,speaker_id:Number(voice)}})});
  const job=await response.json();if(!response.ok)throw new Error(job.error||'tts_job_enqueue_failed');
  ttsJobId=job.id;sessionStorage.setItem('bqi_tts_job_id',ttsJobId);message.textContent='Đã nhận tác vụ '+ttsJobId+'. Đang xử lý.';await refreshOps();
 }catch(e){message.textContent='Không thể tạo giọng đọc: '+e.message}
 finally{button.disabled=false}
}
async function useTTSAudioForPipeline(){
 if(!ttsJobId||!sessionToken)return;
 const message=document.getElementById('tts-message');
 message.textContent='Đang chuyển WAV từ Piper sang dây chuyền dựng video…';
 try{
  const response=await fetch('/api/assets/audio/from-tts',{method:'POST',headers:{'Authorization':'Bearer '+sessionToken,'Content-Type':'application/json'},body:JSON.stringify({job_id:ttsJobId})});
  const data=await response.json();if(!response.ok)throw new Error(data.error||'tts_audio_transfer_failed');
  generatedAudioAssetId=data.asset_id;sessionStorage.setItem('bqi_generated_audio_asset_id',generatedAudioAssetId);
  document.getElementById('media-audio').value='';
  message.textContent='Đã nối giọng đọc vào Studio. Chọn các video MP4, nhập chủ đề và bấm GHÉP VIDEO.';
  document.getElementById('media-message').textContent='Đã nhận WAV từ Piper; không cần tải tệp WAV về điện thoại.';
  document.getElementById('voice').scrollIntoView({behavior:'smooth',block:'center'});
 }catch(e){message.textContent='Không thể chuyển WAV: '+e.message;}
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
async function createCQOReview(){
 const renderId=document.getElementById('tiktok-render-job').value;
 const status=document.getElementById('cqo-review-status');
 if(!sessionToken||!renderId){status.textContent='Cần đăng nhập và chọn video đã dựng.';return}
 const facts=document.getElementById('cqo-fact').checked;
 const audio=document.getElementById('cqo-audio').checked;
 const rights=document.getElementById('cqo-rights').checked;
 const exported=document.getElementById('cqo-export').checked;
 const sources=document.getElementById('cqo-sources').value.split(/[\s,]+/).map(x=>x.trim()).filter(Boolean);
 const render=latestJobs.find(j=>j.id===renderId);
 const brief=render?.result?.editorial_brief?.separate_formats?.short?.script||'';
 const rightsEvidence=render?.payload?.rights_evidence||{};
 const requiredRights=['rights_owner','license_scope','commercial_use','derivative_use','territory','proof_reference'];
 const missingRights=requiredRights.filter(key=>!String(rightsEvidence[key]||'').trim());
 if(!facts||!audio||!rights||!exported||!sources.length){status.textContent='Chưa đủ điều kiện: cần xác nhận đủ 4 bước và cung cấp URL nguồn đã kiểm chứng.';return}
 if(missingRights.length){status.textContent='Thiếu hồ sơ quyền sử dụng: '+missingRights.join(', ')+'. Hãy bổ sung thông tin giấy phép và chạy lại dây chuyền.';return}
 if(!brief){status.textContent='Không tìm thấy kịch bản gốc trong tác vụ. Không thể tạo phiếu CQO tự động.';return}
 if(!confirm('Bạn xác nhận đã tự kiểm tra thực tế toàn bộ các mục, bao gồm quyền thương mại của mọi tư liệu? Chỉ tiếp tục nếu đúng.'))return;
 status.textContent='Đang gửi phiếu CQO…';
 try{
  const response=await fetch('/api/jobs',{method:'POST',headers:{'Authorization':'Bearer '+sessionToken,'Content-Type':'application/json'},body:JSON.stringify({kind:'quality_review',payload:{render_job_id:renderId,script:brief,fact_check_verified_by_reviewer:true,fact_check_source_urls:sources,audio_checked:true,media_rights_cleared:true,rights_evidence:rightsEvidence,export_checked:true}})});
  const data=await response.json();if(!response.ok)throw new Error(data.error||'cqo_review_enqueue_failed');
  status.textContent='Đã tạo phiếu '+data.id+'. Chờ CQO kiểm tra tệp MP4 và cập nhật kết quả.';
  await refreshOps();
 }catch(error){status.textContent='Không thể tạo phiếu CQO: '+error.message}
}
function refreshTikTokUploadOptions(){
 const render=document.getElementById('tiktok-render-job'),quality=document.getElementById('tiktok-quality-job');
 const oldRender=render.value,oldQuality=quality.value;
 const renderJobs=latestJobs.filter(j=>['video_render','content_pipeline'].includes(j.kind)&&j.status==='completed'&&(j.result?.video_path||j.result?.render?.video_path));
 render.innerHTML='<option value="">Chọn video MP4 đã dựng…</option>'+renderJobs.map(j=>'<option value="'+safeText(j.id)+'">'+safeText(j.id)+' · '+safeText(j.kind==='content_pipeline'?'pipeline':'video')+' · '+safeText(j.result?.file_size_bytes||j.result?.render?.file_size_bytes||'')+' bytes</option>').join('');
 if(renderJobs.some(j=>j.id===oldRender))render.value=oldRender;
 const qualityJobs=latestJobs.filter(j=>j.kind==='quality_review'&&j.status==='completed'&&j.result?.publishable===true&&j.payload?.render_job_id===render.value);
 quality.innerHTML='<option value="">Chọn kiểm định CQO đạt…</option>'+qualityJobs.map(j=>'<option value="'+safeText(j.id)+'">'+safeText(j.id)+' · CQO PASS</option>').join('');
 if(qualityJobs.some(j=>j.id===oldQuality))quality.value=oldQuality;
 updateTikTokUploadButton();
}
async function uploadTikTokDraft(){
 const renderId=document.getElementById('tiktok-render-job').value,qualityId=document.getElementById('tiktok-quality-job').value;
 if(!renderId||!qualityId||!tiktokConnected||!sessionToken)return;
 if(!window.confirm('Xác nhận gửi video đã qua CQO lên TikTok dưới dạng BẢN NHÁP? Video chưa được đăng công khai.'))return;
 const status=document.getElementById('tiktok-upload-job-status'),button=document.getElementById('tiktok-upload');
 button.disabled=true;status.textContent='Đang xác minh điều kiện và xếp hàng…';
 try{
  const response=await fetch('/api/tiktok/upload-draft',{method:'POST',headers:{'Authorization':'Bearer '+sessionToken,'Content-Type':'application/json'},body:JSON.stringify({render_job_id:renderId,quality_review_job_id:qualityId,confirm_draft_upload:true})});
  const data=await response.json();
  if(!response.ok){status.textContent='Chưa gửi được: '+(data.error||response.status);return}
  tiktokUploadJobId=data.id;sessionStorage.setItem('bqi_tiktok_upload_job_id',tiktokUploadJobId);
  status.textContent='Đã xếp hàng tác vụ '+data.id+'. Đang tải bản nháp…';
  await refreshOps();
 }catch(e){status.textContent='Lỗi gửi bản nháp: '+e.message}
 finally{updateTikTokUploadButton()}
}
async function refreshTikTokUploadStatus(){
 if(!tiktokUploadJobId||!sessionToken)return;
 const status=document.getElementById('tiktok-upload-job-status'),button=document.getElementById('tiktok-upload-refresh');
 button.disabled=true;status.textContent='Đang hỏi trạng thái từ TikTok…';
 try{
  const response=await fetch('/api/tiktok/upload-status',{method:'POST',headers:{'Authorization':'Bearer '+sessionToken,'Content-Type':'application/json'},body:JSON.stringify({job_id:tiktokUploadJobId})});
  const data=await response.json();
  if(!response.ok){status.textContent='Chưa lấy được trạng thái: '+(data.error||response.status);return}
  status.textContent='TikTok: '+data.status+(data.fail_reason?' · '+data.fail_reason:'')+(data.status==='SEND_TO_USER_INBOX'?' · Mở Hộp thư TikTok để hoàn tất bản nháp.':'');
  await refreshOps();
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
async function refreshOps(){try{await refreshTtsStatus();if(!sessionToken){document.getElementById('connection-status').textContent='CHƯA KẾT NỐI';return}const authHeaders={'Authorization':'Bearer '+sessionToken};const [jobsResponse,schedulerResponse,tiktokResponse]=await Promise.all([fetch('/api/jobs',{headers:authHeaders}),fetch('/api/scheduler-status'),fetch('/api/tiktok/status',{headers:authHeaders})]);if(!jobsResponse.ok)throw new Error('Mã quản trị không hợp lệ');const jobs=await jobsResponse.json(),scheduler=await schedulerResponse.json(),tiktok=await tiktokResponse.json();latestJobs=jobs;tiktokConnected=!!tiktok.connected;refreshTikTokUploadOptions();const recentUpload=tiktokUploadJobId?jobs.find(j=>j.id===tiktokUploadJobId):jobs.find(j=>j.kind==='tiktok_upload_draft');if(recentUpload){if(!tiktokUploadJobId){tiktokUploadJobId=recentUpload.id;sessionStorage.setItem('bqi_tiktok_upload_job_id',tiktokUploadJobId)}const r=recentUpload.result||{};document.getElementById('tiktok-upload-job-status').textContent=recentUpload.status==='failed'?(r.publish_id?'Upload đã gián đoạn; kiểm tra trạng thái TikTok trước khi thử lại.':'Tác vụ thất bại: '+(recentUpload.error||'Không rõ nguyên nhân')):recentUpload.status==='completed'?'TikTok: '+(r.tiktok_status||r.status||'Đã xử lý')+' · '+(r.next_step||'Kiểm tra Hộp thư TikTok.'):'Tác vụ '+recentUpload.id+' · '+(statusNames[recentUpload.status]||recentUpload.status);document.getElementById('tiktok-upload-refresh').disabled=!(recentUpload.result?.publish_id&&['failed','completed'].includes(recentUpload.status))}else{document.getElementById('tiktok-upload-refresh').disabled=true}document.getElementById('connection-status').textContent='ĐÃ KẾT NỐI';document.getElementById('tiktok-status').textContent=tiktok.connected?'ĐÃ KẾT NỐI · open_id '+safeText(tiktok.open_id||'')+' · Quyền: '+safeText(tiktok.granted_scopes.join(', ')):'CHƯA KẾT NỐI TÀI KHOẢN TIKTOK';document.getElementById('tiktok-connect').disabled=!tiktok.configured||tiktok.connected;document.getElementById('tiktok-setup-note').textContent=tiktok.configured?(tiktok.connected?'Tài khoản đã liên kết. Quy trình hiện chỉ cho phép tải bản nháp.':'Sẵn sàng mở TikTok để cấp quyền.'):'Thiếu cấu hình Developer App: '+tiktok.missing.join(', ')+' · Đăng ký Redirect URI: '+tiktok.redirect_uri;renderStudioPanels(jobs,scheduler,tiktok);await refreshReadiness();const ttsJob=ttsJobId?jobs.find(j=>j.id===ttsJobId):null;
 document.getElementById('tts-job-status').innerHTML=ttsJob?'<p><b>'+safeText(taskNames[ttsJob.kind]||ttsJob.kind)+'</b> · '+safeText(statusNames[ttsJob.status]||ttsJob.status)+'</p>'+(ttsJob.status==='completed'?'<button onclick="useTTSAudioForPipeline()">DÙNG GIỌNG ĐỌC CHO VIDEO</button> <button onclick="downloadTTSAudio()">TẢI WAV</button>':'')+(ttsJob.error?'<p class="muted">'+safeText(ttsJob.error)+'</p>':''):'<p class="muted">Chưa có tác vụ tạo giọng đọc.</p>';
 const mediaJob=mediaJobId?jobs.find(j=>j.id===mediaJobId):null;
 if(mediaJob){
 const stage=mediaJob.status==='completed'?4:mediaJob.status==='queued'?1:0;
 const labels=['Tệp đầu vào','Đưa vào hàng đợi','Ghép cảnh + thuyết minh','Kiểm tra MP4 bằng FFprobe','Video hoàn thành'];
 document.getElementById('media-job-status').innerHTML='<p><b>'+safeText(taskNames[mediaJob.kind]||mediaJob.kind)+'</b> · '+safeText(statusNames[mediaJob.status]||mediaJob.status)+'</p><div class="progress-track" style="margin:10px 0"><div class="progress-fill" style="width:'+(stage===4?100:stage===1?20:0)+'%"></div></div><ol>'+labels.map((label,i)=>'<li style="color:'+(i<stage?'#16865b':'#64748b')+'">'+safeText(label)+(i===stage&&mediaJob.status==='queued'?' · đang chờ':'')+'</li>').join('')+'</ol>'+(mediaJob.status==='running'?'<p class="muted">Đang xử lý · máy dựng chưa cung cấp phần trăm thực, không hiển thị số ước lượng.</p>':'')+(mediaJob.status==='completed'?'<p><b>Đã kiểm tra:</b> '+safeText((mediaJob.result?.technical_qa||mediaJob.result?.render?.technical_qa)?.resolution||'1080x1920')+' · '+safeText((mediaJob.result?.technical_qa||mediaJob.result?.render?.technical_qa)?.duration_seconds||'')+' giây</p><button onclick="downloadMediaVideo()">TẢI VIDEO MP4</button>':'')+(mediaJob.error?'<p style="color:#bd4141">'+safeText(mediaJob.error)+'</p>':'');
 if(mediaJob.status==='completed'&&mediaPreviewJob!==mediaJob.id)previewMediaVideo(mediaJob.id);
 }else{document.getElementById('media-job-status').innerHTML='<p class="muted">Chưa có tác vụ ghép video.</p>'}
 const history=jobs.filter(j=>['video_render','content_pipeline'].includes(j.kind)).slice(0,10);
 document.getElementById('media-history').innerHTML=history.length?'<h4>Lịch sử sản xuất video</h4>'+history.map(j=>'<div class="job-card">'+safeText(j.id)+' · '+safeText(statusNames[j.status]||j.status)+'</div>').join(''):'';
const latestBatchId=activeBatchId||(jobs.find(j=>j.payload?.trigger==='one_click_company_run'&&j.payload?.batch_id)?.payload.batch_id)||'';const selected=activeBatch.length?activeBatch.map(id=>jobs.find(j=>j.id===id)).filter(Boolean):(latestBatchId?jobs.filter(j=>j.payload?.batch_id===latestBatchId):[]);const done=selected.filter(j=>j.status==='completed').length,running=selected.filter(j=>j.status==='running').length,failed=selected.filter(j=>j.status==='failed').length;const percent=selected.length?Math.round(done/selected.length*100):0;document.getElementById('progress-value').textContent=percent+'%';document.getElementById('progress-fill').style.width=percent+'%';document.getElementById('progress-label').textContent=selected.length?(done===selected.length?'Tất cả tác vụ hoàn tất':failed?'Có tác vụ thất bại':running?'Đang chạy · % là tỷ lệ tác vụ đã hoàn tất':'Đang chờ xử lý'):'Chưa có phiên chạy';document.getElementById('progress-detail').textContent=selected.length?done+'/'+selected.length+' tác vụ hoàn thành ('+percent+'%) · '+running+' đang chạy · '+failed+' thất bại · Lịch nền: '+(scheduler.enabled?'đang bật':'không hoạt động'):'Ấn “Chạy toàn bộ” để bắt đầu.';const searchText=(document.getElementById('task-search')?.value||'').trim().toLowerCase();const statusFilter=document.getElementById('task-filter')?.value||'all';const visibleTasks=selected.filter(j=>(statusFilter==='all'||j.status===statusFilter)&&(!searchText||(taskNames[j.kind]||j.kind).toLowerCase().includes(searchText)||j.id.toLowerCase().includes(searchText)));document.getElementById('task-list').innerHTML=visibleTasks.map(j=>'<div class="job-card"><b>'+safeText(taskNames[j.kind]||j.kind)+'</b> · '+safeText(statusNames[j.status]||j.status)+(j.kind==='trend_to_editorial'&&j.result?'<div class="muted">Nguồn kiểm tra: '+safeText(j.result.research_summary?.sources_checked??'—')+' · Bản thảo: '+safeText(j.result.draft_count??0)+' · Chưa cho phép đăng tự động</div>'+(j.result.editorial_drafts||[]).map((d,i)=>editorialPreview(d,j.id,i)).join(''):'')+(j.error?'<div style="color:#bd4141">'+safeText(j.error)+'</div>':'')+'</div>').join('')||'<p class="muted">Chưa có tác vụ.</p>'}catch(e){document.getElementById('connection-status').textContent='CẦN KIỂM TRA';document.getElementById('progress-detail').textContent=e.message}}

let readinessLastFetch=0;
async function refreshReadiness(force=false){
 const host=document.getElementById('readiness-content');
 if(!sessionToken){host.innerHTML='<p class="muted">Cần đăng nhập quản trị để xem báo cáo readiness.</p>';return}
 if(!force&&Date.now()-readinessLastFetch<30000)return;
 host.innerHTML='<p class="muted">Đang kiểm tra trạng thái các thành phần…</p>';
 try{
  const response=await fetch('/api/readiness',{headers:{'Authorization':'Bearer '+sessionToken}});
  const data=await response.json();
  if(!response.ok)throw new Error(data.error||'Không đọc được readiness');
  readinessLastFetch=Date.now();
  const labels={ready:'SẴN SÀNG',warning:'CẦN LƯU Ý',blocked:'CHƯA SẴN SÀNG'};
  const checks=Array.isArray(data.checks)?data.checks:[];
  const ready=checks.filter(x=>x.status==='ready').length,warning=checks.filter(x=>x.status==='warning').length,blocked=checks.filter(x=>x.status==='blocked').length;
  const cards=checks.map(x=>'<article class="readiness-card"><span class="readiness-state '+safeText(x.status)+'">'+safeText(labels[x.status]||'CHƯA RÕ')+'</span><b>'+safeText(x.label)+'</b><small>'+safeText(x.detail)+'</small></article>').join('');
  const queue=data.queue_last_100||{};
  const queueText=Object.entries(queue).map(([key,value])=>safeText(key)+': '+safeText(value)).join(' · ')||'Chưa có tác vụ';
  host.innerHTML='<div class="readiness-summary"><div><b>'+(data.status==='ready'?'HỆ THỐNG SẴN SÀNG':'HỆ THỐNG CHƯA HOÀN THIỆN')+'</b><br><small>'+ready+' sẵn sàng · '+warning+' lưu ý · '+blocked+' bị chặn</small></div><button type="button" onclick="refreshReadiness(true)">↻ KIỂM TRA LẠI</button></div><div class="readiness-grid">'+cards+'</div><p class="readiness-foot">Hàng đợi '+safeText(data.queue_scope||'')+': '+queueText+'<br>AI connection tested: '+(data.ai_connection_tested?'Có':'Chưa')+' · Đăng công khai tự động: '+(data.tiktok_public_posting_enabled?'Bật':'Tắt')+' · Scheduler: '+safeText(data.scheduler_mode||'')+'<br>Cập nhật: '+safeText(data.generated_at||'—')+'</p>';
 }catch(error){host.innerHTML='<p class="muted">Không tải được readiness: '+safeText(error.message)+' <button type="button" onclick="refreshReadiness(true)">THỬ LẠI</button></p>';}
}

function renderStudioPanels(jobs,scheduler,tiktok){
 const trendJobs=jobs.filter(j=>j.kind==='trend_to_editorial').sort((a,b)=>(b.created_at||'').localeCompare(a.created_at||''));
 const latest=trendJobs[0],summary=latest?.result?.research_summary||{},drafts=(latest?.result?.editorial_drafts||[]);
 const research=document.getElementById('research-content');
 research.innerHTML=[
  ['TRẠNG THÁI NGHIÊN CỨU',latest?(statusNames[latest.status]||latest.status):'Chưa chạy','CRO · '+(latest?.id||'Chưa có mã tác vụ')],
  ['NGUỒN ĐÃ KIỂM TRA',Number.isFinite(summary.sources_checked)?summary.sources_checked:'—','Theo kết quả tác vụ gần nhất'],
  ['BẢN THẢO ĐƯỢC TẠO',Number.isFinite(latest?.result?.draft_count)?latest.result.draft_count:'—','Bản nháp, chưa được duyệt đăng']
 ].map(x=>'<article class="data-card"><span class="data-label">'+safeText(x[0])+'</span><b>'+safeText(x[1])+'</b><small>'+safeText(x[2])+'</small></article>').join('')+
 '<article class="data-card"><span class="data-label">ĐIỀU KIỆN PHÁT HÀNH</span><b>Chưa được phép tự động</b><small>Nguồn, quyền sử dụng và nội dung cần được kiểm chứng trước khi xuất bản.</small></article>';
 const editorial=document.getElementById('editorial-content');
 const aiJobs=jobs.filter(j=>j.kind==='ai_content_brief'&&j.status==='completed'&&j.result);const allDrafts=[...trendJobs.flatMap(j=>(j.result?.editorial_drafts||[]).map((d,i)=>({job:j,d,index:i}))),...aiJobs.map(j=>({job:j,d:j.result,index:0}))].sort((a,b)=>(b.job.created_at||'').localeCompare(a.job.created_at||''));
 editorial.innerHTML=allDrafts.length?allDrafts.slice(0,12).map(x=>editorialPreview(x.d,x.job.id,x.index)).join(''):'<p class="muted">Chưa có bản thảo. Chạy quy trình nghiên cứu để tạo hồ sơ biên tập.</p>';
 const analytics=document.getElementById('analytics-content');
 analytics.innerHTML=[
  ['TIKTOK ACCOUNT',tiktok.connected?'Đã liên kết':'Chưa liên kết',tiktok.connected?'Kết nối đã xác thực; chưa có số liệu hiệu suất trong API hiện tại.':'Kết nối tài khoản để bắt đầu quy trình phân phối.'],
  ['VIDEO PUBLISHED','Chưa có dữ liệu','Không ghi nhận lượt đăng công khai đã xác thực.'],
  ['REVENUE','Chưa có dữ liệu','Chưa kết nối nguồn doanh thu hoặc báo cáo thanh toán.']
 ].map(x=>'<article class="data-card"><span class="data-label">'+safeText(x[0])+'</span><b>'+safeText(x[1])+'</b><small>'+safeText(x[2])+'</small></article>').join('');
 const database=scheduler.database||{},aiConfigured=window.__bqiAiConfigured;
 const system=document.getElementById('system-content');
 system.innerHTML=[
  ['DATABASE',database.backend||'Không rõ',database.warning||'Chưa có thông tin lưu trữ'],
  ['SCHEDULER',scheduler.enabled?'Đang bật':'Không hoạt động',(scheduler.scheduler_mode||'')+' · '+(scheduler.timezone||'')],
  ['AI PROVIDER',aiConfigured?.configured?'Đã cấu hình':'Chưa xác minh',aiConfigured?.configured?(aiConfigured.provider+' · '+aiConfigured.model):'Chưa có xác nhận cấu hình AI'],
  ['MEDIA RUNTIME',document.getElementById('tts-runtime-status')?.textContent||'Đang kiểm tra','Thông tin runtime được đọc từ endpoint năng lực media.']
 ].map(x=>'<article class="data-card"><span class="data-label">'+safeText(x[0])+'</span><b>'+safeText(x[1])+'</b><small>'+safeText(x[2])+'</small></article>').join('');
}
async function refreshStudioConfig(){
 try{const r=await fetch('/api/ai-status');if(r.ok){const j=await r.json();window.__bqiAiConfigured={configured:!!j.configured,provider:j.provider||'—',model:j.model||'—',freeTierConfirmed:!!j.free_tier_confirmed,contentGenerationEnabled:!!j.ai_content_generation_enabled};const button=document.getElementById('ai-script-run');const state=document.getElementById('ai-script-state');button.disabled=!window.__bqiAiConfigured.contentGenerationEnabled;state.textContent=window.__bqiAiConfigured.contentGenerationEnabled?'AI đã bật theo xác nhận Free Tier. Mỗi lần tạo kịch bản cần xác nhận riêng.':'AI chưa được bật: cần cấu hình nhà cung cấp và xác nhận rõ Free Tier; hệ thống không tự gọi API hoặc phát sinh chi phí.';}}catch(_e){}
}
async function runAIContentBrief(){
 const topic=document.getElementById('ai-script-topic').value.trim();
 const facts=document.getElementById('ai-script-facts').value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
 const urls=document.getElementById('ai-script-sources').value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
 const state=document.getElementById('ai-script-state'),button=document.getElementById('ai-script-run');
 if(!sessionToken){document.querySelector('details').open=true;state.textContent='Hãy kết nối quản trị trước khi tạo bản thảo.';return}
 if(!window.__bqiAiConfigured?.contentGenerationEnabled){state.textContent='Đang khóa an toàn: Free Tier chưa được xác nhận trong cấu hình máy chủ.';return}
 if(!topic){state.textContent='Hãy nhập chủ đề.';return}
 if(facts.length&&!urls.length){state.textContent='Cần thêm URL nguồn cho dữ kiện đã kiểm chứng.';return}
 if(!confirm('Xác nhận tạo một bản thảo bằng AI. Chỉ tiếp tục nếu nhà cung cấp/model đã được xác nhận thuộc Free Tier; thao tác sẽ tiêu thụ hạn mức API. Bản thảo không tự đăng.'))return;
 button.disabled=true;state.textContent='Đang gửi yêu cầu tạo kịch bản…';
 try{
  const response=await fetch('/api/jobs',{method:'POST',headers:{'Authorization':'Bearer '+sessionToken,'Content-Type':'application/json'},body:JSON.stringify({kind:'ai_content_brief',payload:{topic,verified_facts:facts,fact_check_source_urls:urls,confirm_free_ai_call:true}})});
  const job=await response.json();if(!response.ok)throw new Error(job.error||'ai_content_job_enqueue_failed');
  state.textContent='Đã nhận tác vụ '+job.id+'. Kịch bản ngắn và dài sẽ xuất hiện khi hoàn tất.';
  await refreshOps();
 }catch(error){state.textContent='Không thể tạo kịch bản: '+error.message}
 finally{button.disabled=!window.__bqiAiConfigured?.contentGenerationEnabled}
}
function initCommandNavigation(){
 const links=[...document.querySelectorAll('.studio-link[data-view]')];
 const activate=()=>{const hash=location.hash||'#overview';let active=links.find(a=>a.getAttribute('href')===hash);if(!active){const targets=links.map(a=>a.getAttribute('href'));active=links.find(a=>targets.some(t=>t===hash))||links[0]}links.forEach(a=>a.classList.toggle('active',a===active));};
 links.forEach(a=>a.addEventListener('click',()=>{links.forEach(x=>x.classList.toggle('active',x===a));}));
 window.addEventListener('hashchange',activate);activate();
}

initCommandNavigation();
refreshStudioConfig();
boot().catch(()=>{});refreshOps();setInterval(refreshOps,4000);
</script></body></html>"""

POLICY_STYLE = """<style>body{font:16px/1.7 system-ui,sans-serif;background:#f3f6fc;color:#182538;margin:0;padding:24px}main{max-width:820px;margin:auto;background:white;padding:32px;border-radius:16px}h1,h2{color:#244d91}a{color:#285fc8}</style>"""
PRIVACY_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Privacy Policy | BQI.P11</title>""" + POLICY_STYLE + """</head><body><main><a href="/">BQI.P11</a><h1>Privacy Policy</h1><p>Last updated: December 30, 2026</p><p>BQI.P11 Autonomous provides content preparation, media processing, review, and user-directed TikTok connection workflows.</p><h2>Information processed</h2><p>When you use the Service, it may process TikTok account identifiers and permissions returned after authorization; OAuth access and refresh tokens; content and workflow metadata; media files you submit; and technical logs needed for security and troubleshooting.</p><h2>Use of information</h2><p>Information is used to connect your TikTok account at your request, prepare and review content, process media, maintain task status, secure the Service, and troubleshoot errors. Public posting is not performed without a separate user action and confirmation.</p><h2>Storage and sharing</h2><p>TikTok tokens are designed to be encrypted when stored. Information may be processed by the hosting and database providers used to operate the Service and by TikTok when you authorize TikTok features. Uploaded media currently uses temporary hosting storage and may be removed after a restart or redeployment. We do not sell personal information.</p><h2>Retention and your choices</h2><p>Retention depends on operational needs and provider capabilities. You may revoke TikTok permissions through TikTok account settings. To request access, correction, or deletion of information associated with your use, contact us using the address below.</p><h2>Security and changes</h2><p>Reasonable safeguards are used, including authenticated administrative endpoints and encrypted token storage. No online service can guarantee absolute security. This policy may be updated as the Service changes.</p><h2>Contact</h2><p><a href="mailto:quatbqi.p11@gmail.com">quatbqi.p11@gmail.com</a></p></main></body></html>"""
TERMS_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Terms of Service | BQI.P11</title>""" + POLICY_STYLE + """</head><body><main><a href="/">BQI.P11</a><h1>Terms of Service</h1><p>Last updated: December 30, 2026</p><p>These Terms govern use of BQI.P11 Autonomous. By using the Service, you agree to these Terms.</p><h2>Service</h2><p>The Service provides tools for content research, preparation, media processing, quality review, and user-directed TikTok account connection and upload workflows. Features may be limited or interrupted by hosting and third-party constraints.</p><h2>Your responsibilities</h2><p>You must use accounts you control or are authorized to manage, protect your credentials, and ensure that you own or have permission for all content, audio, voices, images, and other materials you submit or distribute. Rights-review forms do not grant licenses or prove ownership.</p><h2>TikTok integration</h2><p>TikTok features are subject to TikTok terms, policies, review status, availability, and granted permissions. We do not guarantee approval, upload success, reach, monetization, or continued API access. Users must review and confirm upload actions; public posting is not promised as an automatic process.</p><h2>Prohibited use</h2><p>You may not infringe rights, impersonate others, distribute unlawful content, bypass platform safeguards, interfere with the Service, or access accounts or data without authorization.</p><h2>Availability and disclaimer</h2><p>The Service is provided on an as-available basis. Keep your own copies of important source files and outputs. To the extent permitted by law, we disclaim warranties of uninterrupted operation and fitness for a particular purpose. Nothing excludes liability that cannot legally be excluded.</p><h2>Changes and contact</h2><p>We may update these Terms as the Service changes. Questions: <a href="mailto:quatbqi.p11@gmail.com">quatbqi.p11@gmail.com</a>.</p></main></body></html>"""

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
        self.send_response(200 if urlparse(self.path).path in ("/", "/health", "/privacy-policy", "/terms-of-service") else 404)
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
                if not render_job or render_job.get("kind") not in ("video_render", "content_pipeline") or render_job.get("status") != "completed":
                    self.send_json(409, {"error": "completed_video_render_or_pipeline_required"}); return
                if not quality_job or quality_job.get("kind") != "quality_review" or quality_job.get("status") != "completed":
                    self.send_json(409, {"error": "completed_quality_review_required"}); return
                if (quality_job.get("payload") or {}).get("render_job_id") != render_id or (quality_job.get("result") or {}).get("publishable") is not True:
                    self.send_json(409, {"error": "cqo_quality_and_rights_gate_not_passed"}); return
                render_result = render_job.get("result") or {}
                video_path_value = render_result.get("video_path") or (render_result.get("render") or {}).get("video_path", "")
                video_path = Path(str(video_path_value)).resolve()
                if video_path.parent != OUTPUT_ROOT.resolve() or video_path.suffix.lower() != ".mp4" or not video_path.is_file():
                    self.send_json(409, {"error": "rendered_video_file_not_available"}); return
                if video_path.stat().st_size > 256 * 1024 * 1024:
                    self.send_json(413, {"error": "tiktok_video_exceeds_256mb_limit"}); return
                with video_path.open("rb") as handle:
                    if handle.read(12)[4:8] != b"ftyp":
                        self.send_json(409, {"error": "rendered_file_is_not_valid_mp4"}); return
                existing_upload = STORE.find_tiktok_upload_for_render(render_id)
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
        if path == "/api/assets/audio/from-tts":
            try:
                length = min(int(self.headers.get("Content-Length", "0")), 4096)
                payload = json.loads(self.rfile.read(length) or b"{}")
                job_id = str(payload.get("job_id", ""))
                if not re.fullmatch(r"[a-f0-9]{12}", job_id):
                    self.send_json(400, {"error": "invalid_tts_job_id"}); return
                job = STORE.get(job_id)
                if not job or job.get("kind") != "tts_render_piper" or job.get("status") != "completed":
                    self.send_json(409, {"error": "completed_piper_tts_job_required"}); return
                source_root = (MEDIA_ROOT / "tts").resolve()
                source = (source_root / (job_id + ".wav")).resolve()
                if source.parent != source_root or not source.is_file() or source.stat().st_size <= 44 or source.stat().st_size > 15 * 1024 * 1024:
                    self.send_json(409, {"error": "generated_wav_unavailable_or_invalid_size"}); return
                with source.open("rb") as handle:
                    header = handle.read(12)
                if header[:4] != b"RIFF" or header[8:12] != b"WAVE":
                    self.send_json(409, {"error": "generated_file_is_not_wav"}); return
                asset_id = uuid.uuid4().hex[:24]
                target = (MEDIA_ROOT / (asset_id + ".wav")).resolve()
                if target.parent != MEDIA_ROOT.resolve():
                    self.send_json(400, {"error": "invalid_audio_asset_path"}); return
                from shutil import copyfile
                copyfile(source, target)
                self.send_json(201, {"asset_id": asset_id, "kind": "audio", "size_bytes": target.stat().st_size, "source": "completed_piper_tts", "temporary_storage": True}); return
            except (ValueError, json.JSONDecodeError) as exc:
                self.send_json(400, {"error": str(exc)}); return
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
        if path == "/tiktokNnwBzdWKQf6G7a3h2eiaQ6qt1vJkXntf.txt":
            body = b"tiktok-developers-site-verification=NnwBzdWKQf6G7a3h2eiaQ6qt1vJkXntf"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "public, max-age=300")
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/tiktokeqXbhXT1xrWpIQYCLM1OiMiFwOw0IHwc.txt":
            body = b"tiktok-developers-site-verification=eqXbhXT1xrWpIQYCLM1OiMiFwOw0IHwc"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "public, max-age=300")
            self.end_headers()
            self.wfile.write(body)
            return
        if path in ("/privacy-policy", "/terms-of-service"):
            body = (PRIVACY_PAGE if path == "/privacy-policy" else TERMS_PAGE).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "public, max-age=300")
            self.end_headers()
            self.wfile.write(body)
            return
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
            if not job or job["kind"] not in ("video_render", "content_pipeline") or job["status"] != "completed":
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
        if len(parts) == 4 and parts[:2] == ["api", "jobs"] and parts[3] == "bundle":
            job = STORE.get(parts[2])
            if not job or job["kind"] not in ("content_brief", "content_pipeline", "trend_to_editorial", "ai_content_brief"):
                self.send_json(404, {"error": "editorial_bundle_not_found"}); return
            query = parse_qs(urlparse(self.path).query)
            try:
                draft_index = int((query.get("draft") or ["0"])[0])
                filename, body = export_editorial_bundle(job, draft_index)
            except (TypeError, ValueError) as exc:
                self.send_json(409, {"error": str(exc)}); return
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", 'attachment; filename="' + filename + '"')
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
        if len(parts) == 4 and parts[:2] == ["api", "jobs"] and parts[3] == "subtitles":
            job = STORE.get(parts[2])
            if not job or job["kind"] not in ("content_brief", "content_pipeline", "trend_to_editorial", "ai_content_brief"):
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
            if not job or job["kind"] not in ("content_brief", "content_pipeline", "trend_to_editorial", "ai_content_brief"):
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
        if path == "/api/readiness":
            if not self.authorized():
                self.send_json(401, {"error": "admin_token_invalid" if os.environ.get("BQI_ADMIN_TOKEN") else "admin_token_not_configured"}); return
            media = media_runtime_capabilities()
            piper = piper_tts_status()
            ai = ai_status()
            tiktok_config = tiktok_oauth_configuration()
            tiktok_tokens = STORE.get_tiktok_oauth_tokens()
            tiktok_scopes = {scope.strip() for scope in str((tiktok_tokens or {}).get("scope", "")).replace(" ", ",").split(",") if scope.strip()}
            jobs = STORE.list(100)
            queue = {}
            for item in jobs:
                state = item.get("status", "unknown")
                queue[state] = queue.get(state, 0) + 1
            checks = [
                {"id": "database", "label": "Cơ sở dữ liệu", "status": "ready" if STORE.backend == "postgresql" else "warning", "detail": "PostgreSQL" if STORE.backend == "postgresql" else "SQLite — không phù hợp lưu trữ production"},
                {"id": "scheduler", "label": "Bộ lập lịch", "status": "ready" if SCHEDULER.is_alive() else "blocked", "detail": "Đang chạy trong tiến trình; Render Free có thể tạm dừng khi ngủ." if SCHEDULER.is_alive() else "Bộ lập lịch chưa chạy"},
                {"id": "video", "label": "Dựng video", "status": "ready" if media.get("video_render_ready") else "blocked", "detail": "FFmpeg và FFprobe sẵn sàng" if media.get("video_render_ready") else "Thiếu FFmpeg hoặc FFprobe"},
                {"id": "voice", "label": "Tạo giọng đọc", "status": "ready" if media.get("voice_synthesis_ready") else ("warning" if piper.get("configured") else "blocked"), "detail": "Bộ máy giọng đọc cục bộ khả dụng" if media.get("voice_synthesis_ready") else ("Đã cấu hình Piper từ xa; cần kiểm tra kết nối thực tế trước khi chạy" if piper.get("configured") else "Chưa có bộ máy giọng đọc khả dụng trên máy chủ")},
                {"id": "piper_remote", "label": "Piper tiếng Việt từ xa", "status": "warning" if piper.get("configured") else "blocked", "detail": ("Đã cấu hình endpoint HTTPS và token; trạng thái kết nối chưa được xác minh trong readiness." if piper.get("configured") else "Chưa cấu hình endpoint HTTPS hoặc token Piper.")},
                {"id": "ai", "label": "AI tạo nội dung", "status": "warning" if ai.get("configured") else "blocked", "detail": "Đã cấu hình; chưa kiểm tra kết nối hoặc hạn mức miễn phí" if ai.get("configured") else "Chưa cấu hình nhà cung cấp AI"},
                {"id": "ai_free_tier", "label": "Quyền gọi AI Free Tier", "status": "ready" if os.environ.get("BQI_AI_FREE_TIER_CONFIRMED", "").strip().lower() in {"1", "true", "yes"} and ai.get("configured") else "warning", "detail": "Đã được xác nhận bởi quản trị cấu hình; mỗi lần gọi vẫn cần xác nhận riêng." if os.environ.get("BQI_AI_FREE_TIER_CONFIRMED", "").strip().lower() in {"1", "true", "yes"} and ai.get("configured") else "Đang khóa AI: chưa xác nhận hạn mức Free Tier, hệ thống không gọi API."},
                {"id": "tiktok_app", "label": "TikTok Developer App", "status": "ready" if tiktok_config.get("configured") else "blocked", "detail": "Đã có cấu hình OAuth" if tiktok_config.get("configured") else "Thiếu cấu hình OAuth cần thiết"},
                {"id": "tiktok_account", "label": "Tài khoản TikTok", "status": "ready" if tiktok_tokens and "video.upload" in tiktok_scopes else "blocked", "detail": "Đã liên kết quyền tải bản nháp" if tiktok_tokens and "video.upload" in tiktok_scopes else "Chưa liên kết tài khoản có quyền video.upload"},
                {"id": "media_storage", "label": "Lưu trữ video lâu dài", "status": "warning", "detail": "Tệp media đang lưu trên ổ tạm của Render; cần kho lưu trữ bền vững."},
                {"id": "analytics", "label": "Phân tích và doanh thu", "status": "blocked", "detail": "Chưa có kết nối dữ liệu phân tích TikTok."},
            ]
            self.send_json(200, {
                "status": "ready" if all(item["status"] == "ready" for item in checks) else "incomplete",
                "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "checks": checks,
                "queue_last_100": queue,
                "queue_scope": "last_100_jobs_only",
                "ai_connection_tested": False,
                "tiktok_public_posting_enabled": False,
                "scheduler_mode": "in_process_best_effort",
            }); return
        if path == "/api/scheduler-status":
            self.send_json(200, {"enabled": SCHEDULER.is_alive(), "scheduler_mode": "in_process_best_effort", "timezone": "Asia/Ho_Chi_Minh", "daily_run_after_hour": SCHEDULER.hour, "tasks": ["system_audit", "department_report", "trend_to_editorial"], "ai_usage": "not_scheduled", "recovered_jobs_on_startup": RECOVERED_JOBS, "execution": STORE.schedule_diagnostics(), "database": {"backend": STORE.backend, "path": str(STORE.path), "durability": "managed_postgresql" if STORE.backend == "postgresql" else ("ephemeral_filesystem" if str(STORE.path).startswith("/tmp/") else "path_configured_check_host_storage"), "warning": "PostgreSQL connection established at startup." if STORE.backend == "postgresql" else "Render Free may sleep; in-process scheduler stops while asleep and /tmp data is not durable across restarts or deploys."}}); return
        if path == "/api/agents":
            self.send_json(200, AGENTS); return
        if path == "/api/ai-status":
            report = ai_status()
            report["free_tier_confirmed"] = os.environ.get("BQI_AI_FREE_TIER_CONFIRMED", "").strip().lower() in {"1", "true", "yes"}
            report["ai_content_generation_enabled"] = bool(report.get("configured") and report["free_tier_confirmed"])
            self.send_json(200, report); return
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