from __future__ import annotations
import json
import os
import re
import logging
import shutil
import subprocess
import importlib.util
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from ai_provider import complete as ai_complete
from research import discover_trends
from media_pipeline import OUTPUT_ROOT, render_vertical_video, inspect_rendered_video
from tts_provider import synthesize_vipocket
from donglao_tts_provider import synthesize_donglao
from vieneu_tts_provider import synthesize_vieneu
from piper_tts_provider import status as piper_remote_status, synthesize_piper

ROOT = Path(__file__).resolve().parent
logger = logging.getLogger("bqi.worker")
DB_PATH = os.environ.get("BQI_DB_PATH", "/tmp/bqi_tiktok_jobs.sqlite3")
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
LOCK = threading.RLock()
AGENTS = [
    {"id":"ceo","title":"AI CEO","department":"Executive","capabilities":["system_audit","department_report","ai_task"],"state":"provider_dependent"},
    {"id":"coo","title":"AI COO","department":"Operations","capabilities":["department_report"],"state":"orchestrator_stub"},
    {"id":"cto","title":"AI CTO","department":"Technology","capabilities":["system_audit"],"state":"orchestrator_stub"},
    {"id":"cro","title":"AI CRO","department":"Research","capabilities":["trend_research"],"state":"active_rule_based"},
    {"id":"cco","title":"AI CCO","department":"Editorial","capabilities":["content_brief","ai_content_brief"],"state":"provider_gated_ai_plus_rule_based"},
    {"id":"clo","title":"AI CLO","department":"Rights & Compliance","capabilities":["rights_review"],"state":"active_rule_based"},
    {"id":"cqo","title":"AI CQO","department":"Quality","capabilities":["quality_review"],"state":"active_rule_based"},
    {"id":"cmo","title":"AI CMO","department":"Growth","capabilities":["growth_report"],"state":"active_rule_based"},
    {"id":"cfo","title":"AI CFO","department":"Finance","capabilities":["revenue_report"],"state":"active_rule_based"},
]

def media_runtime_capabilities():
    """Inspect already-installed local media tools without downloading or spending."""
    binaries = ("ffmpeg", "ffprobe", "espeak-ng", "espeak", "node", "cargo", "rustc", "cmake", "c++", "vipocket-phonemizer")
    modules = ("PIL", "imageio_ffmpeg", "edge_tts", "gtts", "onnxruntime", "numpy", "soundfile", "donglaotts", "vieneu")
    found_binaries = {name: shutil.which(name) for name in binaries}
    found_modules = {name: importlib.util.find_spec(name) is not None for name in modules}
    runtime_versions = {}
    for name, command in (("node", ["node", "--version"]), ("npm", ["npm", "--version"]), ("cargo", ["cargo", "--version"]), ("rustc", ["rustc", "--version"])):
        if found_binaries.get(name):
            try:
                version = subprocess.run(command, capture_output=True, text=True, timeout=5, check=False)
                runtime_versions[name] = version.stdout.strip() if version.returncode == 0 else None
            except (OSError, subprocess.TimeoutExpired):
                runtime_versions[name] = None
        else:
            runtime_versions[name] = None
    memory = {}
    for path, key in (("/sys/fs/cgroup/memory.max", "container_limit_bytes"), ("/sys/fs/cgroup/memory.current", "container_current_bytes")):
        try:
            raw = Path(path).read_text().strip()
            memory[key] = int(raw) if raw.isdigit() else None
        except OSError:
            memory[key] = None
    ready = bool(found_binaries["ffmpeg"] and found_binaries["ffprobe"])
    vipocket_prerequisites = {
        "phonemizer_cli": bool(found_binaries["vipocket-phonemizer"]),
        "rust_toolchain": bool(found_binaries["cargo"] and found_binaries["rustc"]),
        "onnxruntime": found_modules["onnxruntime"],
        "numpy": found_modules["numpy"],
        "soundfile": found_modules["soundfile"],
    }
    vipocket_ready = all(vipocket_prerequisites[key] for key in ("phonemizer_cli", "onnxruntime", "numpy", "soundfile"))
    donglao_cpp = ROOT / "donglao-tts" / "cpp"
    donglao_prerequisites = {
        "cpp_tools": (donglao_cpp / "tools" / "dtts_py.py").is_file(),
        "native_library": (donglao_cpp / "build-native" / "libdtts_c.so").is_file(),
        "text_frontend": found_modules["donglaotts"],
        "cmake": bool(found_binaries["cmake"]),
        "cxx_compiler": bool(found_binaries["c++"]),
        "enabled": os.environ.get("BQI_DONGLAO_ENABLED", "").strip().lower() in {"1", "true", "yes"},
    }
    donglao_ready = all(donglao_prerequisites.values())
    vieneu_min_memory = int(os.environ.get("BQI_VIENEU_MIN_MEMORY_BYTES", str(2 * 1024 * 1024 * 1024)))
    vieneu_enabled = os.environ.get("BQI_VIENEU_ENABLED", "").strip().lower() in {"1", "true", "yes"}
    vieneu_memory_ok = memory.get("container_limit_bytes") is not None and memory.get("container_limit_bytes", 0) >= vieneu_min_memory
    vieneu_prerequisites = {
        "enabled": vieneu_enabled,
        "python_sdk": found_modules["vieneu"],
        "memory_limit_at_least_2gb": vieneu_memory_ok,
    }
    vieneu_ready = all(vieneu_prerequisites.values())
    return {
        "status": "render_toolchain_available" if ready else "render_toolchain_incomplete",
        "binaries": found_binaries,
        "python_modules": found_modules,
        "runtime_versions": runtime_versions,
        "memory": memory,
        "video_render_ready": ready,
        "voice_synthesis_ready": bool(vipocket_ready or donglao_ready or vieneu_ready or piper_remote_status()["configured"]),
        "voice_synthesis_adapters": {"vipocket": vipocket_ready, "donglao": donglao_ready, "vieneu": vieneu_ready, "piper_remote": piper_remote_status()["configured"]},
        "piper_remote_tts_configured": piper_remote_status()["configured"],
        "piper_remote_tts": piper_remote_status(),
        "vieneu_tts_ready": vieneu_ready,
        "vieneu_prerequisites": vieneu_prerequisites,
        "vieneu_min_memory_bytes": vieneu_min_memory,
        "detected_but_unintegrated_voice_tools": {
            "espeak_ng": bool(found_binaries["espeak-ng"]),
            "espeak": bool(found_binaries["espeak"]),
            "edge_tts_module": found_modules["edge_tts"],
            "gtts_module": found_modules["gtts"],
        },
        "vipocket_tts_ready": vipocket_ready,
        "vipocket_prerequisites": vipocket_prerequisites,
        "donglao_tts_ready": donglao_ready,
        "donglao_prerequisites": donglao_prerequisites,
        "tts_model_downloaded": (Path(os.environ.get("BQI_TTS_MODEL", "/tmp/bqi_tts/vipocket_tts_v1_fp16.onnx")).is_file()),
        "tts_dictionary_downloaded": (Path(os.environ.get("BQI_TTS_DICT", "/tmp/bqi_tts/sea_g2p.bin")).is_file()),
        "checks_are_local_only": True,
        "note": "DongLao dùng C++ GGUF qua CppTTS, không cần Node; chỉ kiểm tra runtime cục bộ, không tải phần mềm hoặc mô hình, không gọi API trả phí."
    }


def now():
    return datetime.now(timezone.utc).isoformat()

class PostgresCompatConnection:
    """Small compatibility layer for the existing SQLite-style JobStore SQL."""
    def __init__(self, connection):
        self.connection = connection

    def __enter__(self):
        self.connection.__enter__()
        return self

    def __exit__(self, exc_type, exc, tb):
        return self.connection.__exit__(exc_type, exc, tb)

    def execute(self, query, params=()):
        import re
        statement = query.strip()
        if statement.upper().startswith("INSERT OR IGNORE INTO"):
            statement = re.sub(r"^INSERT OR IGNORE INTO", "INSERT INTO", statement, count=1, flags=re.I)
            statement = statement.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
        statement = statement.replace("?", "%s")
        return self.connection.execute(statement, params)


class JobStore:
    def __init__(self, path=DB_PATH):
        self.database_url = DATABASE_URL
        self.backend = "postgresql" if self.database_url else "sqlite"
        self.path = "neon_postgresql" if self.database_url else path
        if not self.database_url:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        # Opening the connection here validates DATABASE_URL and creates the schema.
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL,
                status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 3, result TEXT,
                error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS scheduled_runs (
                schedule_key TEXT PRIMARY KEY, job_id TEXT NOT NULL, created_at TEXT NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS tiktok_oauth_states (
                state_hash TEXT PRIMARY KEY, expires_at REAL NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS tiktok_oauth_tokens (
                id TEXT PRIMARY KEY, access_token_ciphertext TEXT NOT NULL,
                refresh_token_ciphertext TEXT NOT NULL, open_id TEXT NOT NULL,
                scope TEXT NOT NULL, access_expires_at REAL NOT NULL,
                refresh_expires_at REAL NOT NULL, updated_at TEXT NOT NULL
            )""")

    def connect(self):
        if self.database_url:
            import psycopg
            from psycopg.rows import dict_row
            connection = psycopg.connect(
                self.database_url,
                row_factory=dict_row,
                connect_timeout=10,
            )
            return PostgresCompatConnection(connection)
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    def enqueue(self, kind, payload):
        if kind not in {"system_audit", "department_report", "ai_task", "ai_content_brief", "trend_research", "trend_to_editorial", "content_brief", "rights_review", "quality_review", "growth_report", "revenue_report", "content_pipeline", "video_render", "tts_render", "tts_render_donglao", "tts_render_vieneu", "tts_render_piper", "tiktok_upload_draft"}:
            raise ValueError("unsupported_task_type")
        job_id = uuid.uuid4().hex[:12]
        stamp = now()
        with LOCK, self.connect() as db:
            db.execute("INSERT INTO jobs(id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,'queued',?,?)",
                       (job_id, kind, json.dumps(payload, ensure_ascii=False), stamp, stamp))
        return self.get(job_id)

    def recover_interrupted(self):
        """Requeue jobs left running after a process restart, preserving retry limits."""
        stamp = now()
        with LOCK, self.connect() as db:
            rows = db.execute("SELECT id,kind,attempts,max_attempts FROM jobs WHERE status='running'").fetchall()
            recovered = 0
            for row in rows:
                if row["kind"] == "tiktok_upload_draft":
                    # An external upload may already have reached TikTok. Never replay it blindly.
                    db.execute("UPDATE jobs SET status='failed',error=?,updated_at=? WHERE id=?",
                               ("Upload interrupted; check the saved TikTok publish ID before any retry.", stamp, row["id"]))
                elif row["attempts"] < row["max_attempts"]:
                    db.execute("UPDATE jobs SET status='queued',error=?,updated_at=? WHERE id=?",
                               ("Recovered after worker restart; retry pending.", stamp, row["id"]))
                else:
                    db.execute("UPDATE jobs SET status='failed',error=?,updated_at=? WHERE id=?",
                               ("Worker restarted after retry limit was reached.", stamp, row["id"]))
                recovered += 1
        if recovered:
            logger.warning("recovered_interrupted_jobs count=%s", recovered)
        return recovered

    def enqueue_scheduled(self, schedule_key, kind, payload):
        """Atomically record a schedule occurrence and enqueue it at most once."""
        if kind not in {"system_audit", "department_report", "trend_research", "trend_to_editorial"}:
            raise ValueError("unsupported_scheduled_task_type")
        job_id = uuid.uuid4().hex[:12]
        stamp = now()
        body = json.dumps(payload, ensure_ascii=False)
        with LOCK, self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS scheduled_runs (schedule_key TEXT PRIMARY KEY, job_id TEXT NOT NULL, created_at TEXT NOT NULL)")
            inserted = db.execute("INSERT OR IGNORE INTO scheduled_runs(schedule_key,job_id,created_at) VALUES(?,?,?)",
                                  (schedule_key, job_id, stamp)).rowcount
            if not inserted:
                return None
            db.execute("INSERT INTO jobs(id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,'queued',?,?)",
                       (job_id, kind, body, stamp, stamp))
        return self.get(job_id)

    def save_tiktok_oauth_state(self, state_hash, expires_at):
        with LOCK, self.connect() as db:
            db.execute(
                "INSERT INTO tiktok_oauth_states(state_hash,expires_at) VALUES(?,?) "
                "ON CONFLICT(state_hash) DO UPDATE SET expires_at=excluded.expires_at",
                (state_hash, float(expires_at)),
            )

    def consume_tiktok_oauth_state(self, state_hash):
        with LOCK, self.connect() as db:
            row = db.execute(
                "SELECT expires_at FROM tiktok_oauth_states WHERE state_hash=?",
                (state_hash,),
            ).fetchone()
            db.execute("DELETE FROM tiktok_oauth_states WHERE state_hash=?", (state_hash,))
        return bool(row and float(row["expires_at"]) > time.time())

    def save_tiktok_oauth_tokens(self, access_token_ciphertext, refresh_token_ciphertext,
                                 open_id, scope, access_expires_at, refresh_expires_at):
        with LOCK, self.connect() as db:
            db.execute(
                """INSERT INTO tiktok_oauth_tokens(
                    id,access_token_ciphertext,refresh_token_ciphertext,open_id,scope,
                    access_expires_at,refresh_expires_at,updated_at
                ) VALUES('default',?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    access_token_ciphertext=excluded.access_token_ciphertext,
                    refresh_token_ciphertext=excluded.refresh_token_ciphertext,
                    open_id=excluded.open_id,scope=excluded.scope,
                    access_expires_at=excluded.access_expires_at,
                    refresh_expires_at=excluded.refresh_expires_at,
                    updated_at=excluded.updated_at""",
                (access_token_ciphertext, refresh_token_ciphertext, open_id, scope,
                 float(access_expires_at), float(refresh_expires_at), now()),
            )

    def get_tiktok_oauth_tokens(self):
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM tiktok_oauth_tokens WHERE id='default'"
            ).fetchone()
        return dict(row) if row else None

    def delete_tiktok_oauth_tokens(self):
        with LOCK, self.connect() as db:
            db.execute("DELETE FROM tiktok_oauth_tokens WHERE id='default'")

    def get(self, job_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return self.serialize(row) if row else None

    def list(self, limit=50):
        with self.connect() as db:
            rows = db.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (min(max(int(limit),1),100),)).fetchall()
        return [self.serialize(row) for row in rows]

    def find_tiktok_upload_for_render(self, render_job_id):
        # Inspect the complete upload history, not just the dashboard's latest 100 jobs.
        with self.connect() as db:
            rows = db.execute("SELECT * FROM jobs WHERE kind='tiktok_upload_draft' ORDER BY created_at DESC").fetchall()
        for row in rows:
            item = self.serialize(row)
            if (item.get("payload") or {}).get("render_job_id") == render_job_id:
                # Never create a second upload for the same render, even if the first
                # attempt failed before its publish ID could be persisted.
                return item
        return None

    def schedule_diagnostics(self, limit=10):
        """Return safe aggregate queue and schedule metadata; never expose task payloads."""
        with self.connect() as db:
            status_rows = db.execute("SELECT status, COUNT(*) AS total FROM jobs GROUP BY status").fetchall()
            kind_rows = db.execute("SELECT kind, status, COUNT(*) AS total FROM jobs GROUP BY kind, status").fetchall()
            recent = db.execute(
                """SELECT s.schedule_key, s.job_id, s.created_at, j.kind, j.status, j.result
                   FROM scheduled_runs s LEFT JOIN jobs j ON j.id=s.job_id
                   ORDER BY s.created_at DESC LIMIT ?""",
                (min(max(int(limit), 1), 25),)
            ).fetchall()
        recent_runs = []
        for row in recent:
            item = {key: row[key] for key in ("schedule_key", "job_id", "created_at", "kind", "status")}
            if row["kind"] == "trend_to_editorial":
                result_available = bool(row["result"])
                result_parse_ok = False
                result = {}
                if result_available:
                    try:
                        parsed = json.loads(row["result"])
                        if isinstance(parsed, dict):
                            result = parsed
                            result_parse_ok = True
                    except (TypeError, ValueError):
                        pass
                research = result.get("research_summary") or {}
                item["result_summary"] = {
                    "result_available": result_available,
                    "result_parse_ok": result_parse_ok,
                    "status": result.get("status", "result_unavailable"),
                    "draft_count": result.get("draft_count"),
                    "research": {
                        key: research.get(key)
                        for key in ("status", "sources_checked", "sources_available", "candidate_count", "source_errors")
                        if key in research
                    },
                    "publishable": bool(result.get("publishable", False)),
                    "publication_status": result.get("publication_status", "unknown"),
                }
            recent_runs.append(item)
        return {
            "job_counts_by_status": {row["status"]: row["total"] for row in status_rows},
            "job_counts_by_kind": [
                {"kind": row["kind"], "status": row["status"], "count": row["total"]}
                for row in kind_rows
            ],
            "recent_scheduled_runs": recent_runs,
        }

    @staticmethod
    def serialize(row):
        item = dict(row)
        item["payload"] = json.loads(item["payload"])
        item["result"] = json.loads(item["result"]) if item["result"] else None
        return item

    def claim(self):
        job_id = None
        with LOCK, self.connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 1").fetchone()
            if not row:
                return None
            changed = db.execute("UPDATE jobs SET status='running',attempts=attempts+1,updated_at=? WHERE id=? AND status='queued'",
                                 (now(), row["id"])).rowcount
            if changed:
                job_id = row["id"]
        # Read only after the transaction commits so the worker sees status='running'.
        return self.get(job_id) if job_id else None

    def finish(self, job_id, result):
        with LOCK, self.connect() as db:
            db.execute("UPDATE jobs SET status='completed',result=?,error=NULL,updated_at=? WHERE id=?",
                       (json.dumps(result, ensure_ascii=False), now(), job_id))

    def finish_failed(self, job_id, result, error="External upload interrupted; check remote status before retrying."):
        with LOCK, self.connect() as db:
            db.execute("UPDATE jobs SET status='failed',result=?,error=?,updated_at=? WHERE id=?",
                       (json.dumps(result, ensure_ascii=False), str(error)[:240], now(), job_id))

    def update_result(self, job_id, result, status=None):
        with LOCK, self.connect() as db:
            db.execute("UPDATE jobs SET result=?,status=COALESCE(?,status),updated_at=? WHERE id=?",
                       (json.dumps(result, ensure_ascii=False), status, now(), job_id))

    def fail(self, job, allow_retry=True):
        """Retry transient failures, but never blindly retry external TikTok uploads."""
        attempts = job["attempts"]
        status = "queued" if allow_retry and attempts < job["max_attempts"] else "failed"
        retry_delays = (10, 30, 60)
        delay = retry_delays[min(max(attempts - 1, 0), len(retry_delays) - 1)]
        with LOCK, self.connect() as db:
            db.execute("UPDATE jobs SET status=?,error=?,updated_at=? WHERE id=?",
                       (status, "Task execution failed; retry policy applied.", now(), job["id"]))
        if status == "queued":
            logger.warning("task_retry_scheduled id=%s kind=%s attempt=%s delay_seconds=%s",
                           job["id"], job["kind"], attempts, delay)
            time.sleep(delay)

    def retry(self, job_id):
        with LOCK, self.connect() as db:
            changed = db.execute("UPDATE jobs SET status='queued',attempts=0,error=NULL,updated_at=? WHERE id=? AND status IN ('failed','completed')",
                                 (now(), job_id)).rowcount
        return self.get(job_id) if changed else None

def audit_company():
    charter = json.loads((ROOT / "company.json").read_text(encoding="utf-8"))
    required = {"owner","ceo","coo","cto","cco","cro","cmo","cfo","clo","cqo"}
    roles = {x["id"] for x in charter.get("executive_board", [])}
    checks = [
        {"name":"executive_roles","passed":required.issubset(roles)},
        {"name":"departments_present","passed":len(charter.get("departments", [])) >= 8},
        {"name":"no_unlicensed_republication","passed":charter.get("policy",{}).get("no_unlicensed_republication") is True},
        {"name":"no_fake_metrics","passed":charter.get("policy",{}).get("no_fake_metrics") is True},
        {"name":"no_unapproved_spend","passed":charter.get("policy",{}).get("no_unapproved_spend") is True},
    ]
    return {"checks":checks,"passed":sum(x["passed"] for x in checks),"total":len(checks),
            "overall":"passed" if all(x["passed"] for x in checks) else "needs_attention"}

def department_report(payload):
    charter = json.loads((ROOT / "company.json").read_text(encoding="utf-8"))
    wanted = payload.get("department_id")
    departments = [d for d in charter.get("departments",[]) if not wanted or d["id"] == wanted]
    return {"departments":[{"id":d["id"],"name":d["name"],"head":d["head"],
             "teams":d["teams"],"kpis":d["kpis"],"execution_state":"structure_defined_agent_not_connected"} for d in departments]}

def build_narration_drafts(topic, source_facts=None):
    """Build structured short/long original scripts without inventing unverified story facts."""
    topic = str(topic or "").strip() or "[CHỦ ĐỀ CHƯA ĐƯỢC ĐẶT TÊN]"
    facts = [str(item).strip() for item in (source_facts or []) if str(item).strip()]
    verified = bool(facts)
    fact_block = " ".join(facts) if verified else "[CHƯA CÓ DỮ KIỆN ĐÃ KIỂM CHỨNG — KHÔNG TỰ BỔ SUNG TÌNH TIẾT]"
    disclaimer = "Chỉ sử dụng dữ kiện có nguồn; đánh dấu nhận định riêng; không suy đoán diễn biến hoặc danh tính."
    short_scenes = [
        {"time":"00:00-00:04","purpose":"Hook","visual":"Hình ảnh mở đầu có quyền sử dụng; không dùng cảnh phim chưa được cấp phép.","voiceover":f"Có điều gì đáng chú ý trong chủ đề {topic}?","on_screen_text":"ĐIỀU GÌ ĐANG XẢY RA?"},
        {"time":"00:04-00:13","purpose":"Context","visual":"Thẻ tiêu đề và bối cảnh đã xác minh.","voiceover":"[Nêu bối cảnh, tên riêng và nguồn đã kiểm chứng].","on_screen_text":"BỐI CẢNH"},
        {"time":"00:13-00:39","purpose":"Key facts","visual":"Minh họa hoặc tư liệu được cấp phép, khớp từng dữ kiện.","voiceover":fact_block,"on_screen_text":"[TÓM TẮT DỮ KIỆN ĐÃ XÁC MINH]"},
        {"time":"00:39-00:50","purpose":"Takeaway","visual":"Tóm tắt bằng đồ họa nguyên bản.","voiceover":"[Kết luận chỉ dựa trên dữ kiện đã xác minh].","on_screen_text":"ĐIỂM ĐÁNG NHỚ"},
        {"time":"00:50-00:55","purpose":"CTA","visual":"Màn hình kết thúc và nhận diện kênh.","voiceover":"Bạn chú ý nhất chi tiết nào? Hãy chia sẻ ý kiến.","on_screen_text":"BẠN NGHĨ SAO?"}
    ]
    long_scenes = [
        {"time":"00:00-00:20","purpose":"Opening","visual":"Montage tư liệu có quyền sử dụng hoặc đồ họa tự tạo.","voiceover":f"Hôm nay cùng tìm hiểu {topic}, dựa trên những thông tin có thể kiểm chứng.","on_screen_text":"CÂU CHUYỆN HÔM NAY"},
        {"time":"00:20-01:00","purpose":"Context","visual":"Timeline, địa điểm hoặc hồ sơ nhân vật đã xác minh.","voiceover":"[Bối cảnh, nguồn, thời điểm và nhân vật đã xác minh].","on_screen_text":"BỐI CẢNH"},
        {"time":"01:00-02:15","purpose":"Development","visual":"Tư liệu được cấp phép theo trình tự nguồn xác nhận.","voiceover":fact_block,"on_screen_text":"DIỄN BIẾN ĐÃ XÁC MINH"},
        {"time":"02:15-03:30","purpose":"Analysis","visual":"Đồ họa so sánh; phân biệt dữ kiện và nhận định.","voiceover":"[Phân tích có dẫn chứng; ghi rõ đâu là nhận định].","on_screen_text":"PHÂN TÍCH"},
        {"time":"03:30-04:30","purpose":"Summary","visual":"Tóm tắt các mốc đã xác nhận.","voiceover":"[Tóm tắt; nêu rõ thông tin còn chưa chắc chắn nếu có].","on_screen_text":"TỔNG KẾT"},
        {"time":"04:30-05:00","purpose":"CTA","visual":"End card của kênh.","voiceover":"Bạn muốn chúng tôi kiểm chứng thêm khía cạnh nào?","on_screen_text":"THEO DÕI ĐỂ XEM PHẦN TIẾP"}
    ]
    short_narration = [
        f"MỞ ĐẦU: Có điều gì đáng chú ý trong chủ đề {topic}?",
        "BỐI CẢNH: [Nêu bối cảnh, tên riêng và nguồn đã kiểm chứng].",
        f"DIỄN BIẾN: {fact_block}",
        "KẾT: [Kết luận chỉ dựa trên dữ kiện đã xác minh]. Bạn chú ý nhất chi tiết nào?"
    ]
    long_narration = [
        f"MỞ ĐẦU: Hôm nay cùng tìm hiểu {topic}, dựa trên thông tin có thể kiểm chứng.",
        "BỐI CẢNH: [Nêu nguồn, thời điểm, nhân vật và hoàn cảnh đã xác minh].",
        f"DIỄN BIẾN PHẦN 1: {fact_block}",
        "DIỄN BIẾN PHẦN 2: [Bổ sung diễn biến tiếp theo từ nguồn đã kiểm chứng].",
        "ĐIỂM NHẤN: [Phân tích có dẫn chứng; tách biệt nhận định khỏi sự thật].",
        "KẾT: Tóm tắt những điểm đã xác minh và đặt câu hỏi mở."
    ]
    short_plan = ["Cảnh mở gây tò mò", "Cảnh thiết lập bối cảnh", "Cảnh diễn biến", "Cảnh kết và CTA"]
    long_plan = ["Mở đầu", "Bối cảnh", "Diễn biến 1", "Diễn biến 2", "Điểm nhấn", "Kết"]
    return {
        "topic": topic,
        "editorial_status": "draft_ready",
        "short": {"duration_seconds":"35-55","aspect_ratio":"9:16","narration":short_narration,"scene_plan":short_plan,"scenes":short_scenes},
        "long": {"duration_minutes":"3-5","aspect_ratio":"16:9","narration":long_narration,"scene_plan":long_plan,"scenes":long_scenes},
        "formats": {
            "short": {"duration_seconds":"35-55","aspect_ratio":"9:16","scenes":short_scenes},
            "long": {"duration_minutes":"3-5","aspect_ratio":"16:9","scenes":long_scenes}
        },
        "production_notes": {
            "language":"vi-VN",
            "voice_direction":"Tiếng Việt tự nhiên, rõ chữ; nhịp vừa; không giả giọng diễn viên/người thật.",
            "subtitle":"Phụ đề tiếng Việt đồng bộ theo lời dẫn đã duyệt.",
            "music":"Chỉ dùng nhạc tự sáng tác hoặc có giấy phép phù hợp.",
            "visual_rights":"Mỗi cảnh phải có asset_id và bằng chứng quyền sử dụng; nếu thiếu, thay bằng đồ họa nguyên bản.",
            "editorial_safeguard":disclaimer
        },
        "source_facts_provided": len(facts),
        "fact_check_required": True,
        "fact_check_verified_by_reviewer": False,
        "fact_check_source_urls": [],
        "publishable": False,
        "publication_status":"draft_only_not_scheduled",
        "note":"Bản thảo có cấu trúc để biên tập; chưa phải kịch bản được xác minh hoặc video hoàn chỉnh."
    }


def export_content_srt(job, format_key="short"):
    """Export scene voiceovers as a UTF-8 SubRip subtitle draft."""
    if format_key not in ("short", "long"):
        raise ValueError("subtitle_format_invalid")
    result = job.get("result") or {}
    brief = result.get("editorial_brief", result)
    if not isinstance(brief, dict) or brief.get("status") != "draft_ready":
        raise ValueError("editorial_draft_not_available")
    item = (brief.get("separate_formats") or {}).get(format_key) or {}
    scenes = item.get("scenes") or []
    if not scenes:
        raise ValueError("subtitle_scenes_not_available")

    def to_milliseconds(value):
        parts = value.strip().split(":")
        if len(parts) != 2 or not all(part.isdigit() for part in parts):
            raise ValueError("subtitle_timestamp_invalid")
        minutes, seconds = (int(part) for part in parts)
        if seconds > 59:
            raise ValueError("subtitle_timestamp_invalid")
        return (minutes * 60 + seconds) * 1000

    cues = []
    previous_end = 0
    for scene in scenes:
        raw_time = str(scene.get("time", ""))
        match = re.fullmatch(r"\s*(\d{2}:\d{2})\s*-\s*(\d{2}:\d{2})\s*", raw_time)
        if not match:
            raise ValueError("subtitle_timestamp_invalid")
        start_ms, end_ms = map(to_milliseconds, match.groups())
        if start_ms < previous_end or end_ms <= start_ms:
            raise ValueError("subtitle_timeline_invalid")
        previous_end = end_ms
        narration = str(scene.get("voiceover", "")).strip()
        if not narration or (narration.startswith("[") and narration.endswith("]")):
            continue
        cues.append((start_ms, end_ms, narration))

    if not cues:
        raise ValueError("subtitle_narration_not_available")

    def stamp(milliseconds):
        hours, remainder = divmod(milliseconds, 3_600_000)
        minutes, remainder = divmod(remainder, 60_000)
        seconds, millis = divmod(remainder, 1000)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"

    blocks = [
        f"{index}\n{stamp(start)} --> {stamp(end)}\n{text}"
        for index, (start, end, text) in enumerate(cues, 1)
    ]
    return "\n\n".join(blocks) + "\n"



def export_editorial_bundle(job, draft_index=0):
    """Build a portable ZIP containing an editorial draft, subtitles and rights checklist."""
    import io
    import zipfile

    if job.get("kind") == "trend_to_editorial":
        drafts = (job.get("result") or {}).get("editorial_drafts") or []
        if not isinstance(draft_index, int) or draft_index < 0 or draft_index >= len(drafts):
            raise ValueError("editorial_draft_not_found")
        draft = drafts[draft_index]
        brief = {
            "status": "draft_ready",
            "topic": draft.get("topic", "Chưa đặt tên"),
            "publication_status": draft.get("workflow_status", "draft_only_not_scheduled"),
            "separate_formats": draft.get("separate_formats") or {},
            "voiceover_direction": "Lồng tiếng tiếng Việt; cần người duyệt nội dung.",
            "originality_rule": "Biên soạn nguyên bản; không sao chép lời thoại hoặc kịch bản có bản quyền.",
            "media_rule": "Chỉ sử dụng tư liệu có giấy phép hoặc sự cho phép hợp lệ."
        }
        export_job = {"id": job.get("id", "draft"), "kind": "content_brief", "result": brief}
        evidence = draft.get("trend_evidence") or {}
    else:
        brief = (job.get("result") or {}).get("editorial_brief", job.get("result") or {})
        if not isinstance(brief, dict) or brief.get("status") != "draft_ready":
            raise ValueError("editorial_draft_not_available")
        export_job = job
        evidence = brief.get("trend_evidence") or {}

    title = str(brief.get("topic") or "bqi-editorial-draft")
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "-", title).strip("-_").lower()[:48] or "editorial-draft"
    readme = [
        "# BQI.P11 — Gói hồ sơ biên tập",
        "",
        f"Chủ đề: {title}",
        f"Mã công việc: {job.get('id', 'không có')}",
        f"Nguồn tham khảo: {evidence.get('source', 'Chưa ghi nhận')}",
        f"URL nguồn: {evidence.get('url', 'Chưa ghi nhận')}",
        "",
        "## Trạng thái và giới hạn",
        "- Đây là bản nháp nội dung, không phải xác nhận sự thật.",
        "- Quyền sử dụng video, hình ảnh, âm thanh và nhân vật CHƯA ĐƯỢC CẤP.",
        "- Không đăng tải hoặc thương mại hóa trước khi người có thẩm quyền xác minh quyền.",
        "- Các dữ kiện, tên nhân vật và diễn biến cần được kiểm chứng độc lập.",
        "- Không có nội dung nào trong gói này tự động được lên lịch hoặc đăng TikTok.",
        "",
        "## Danh mục tệp",
        "- script.md: kịch bản và hướng dẫn cảnh.",
        "- short.srt / long.srt: phụ đề theo mốc cảnh, nếu lời dẫn đã sẵn sàng.",
        "- rights-review.md: phiếu rà soát quyền và kiểm chứng."
    ]
    rights = """# Phiếu rà soát quyền và kiểm chứng — BQI.P11

> Không được coi việc tìm thấy nội dung công khai trên mạng là giấy phép sử dụng.

## Quyền tư liệu
- [ ] Xác định chủ sở hữu quyền của từng video/ảnh/nhạc/âm thanh.
- [ ] Có văn bản cấp phép hoặc chấp thuận lưu trữ được.
- [ ] Giấy phép cho phép sử dụng thương mại (nếu có kiếm tiền).
- [ ] Giấy phép cho phép chỉnh sửa, cắt ghép và lồng tiếng (nếu cần).
- [ ] Đã kiểm tra phạm vi lãnh thổ, thời hạn và nền tảng.
- [ ] Đã kiểm tra quyền hình ảnh/giọng nói của người xuất hiện.
- [ ] Lưu bằng chứng, URL, ngày cấp và người xác minh.

## Kiểm chứng nội dung
- [ ] Xác minh tên phim/chương trình và nguồn gốc.
- [ ] Xác minh nhân vật, sự kiện và diễn biến được nêu.
- [ ] Mỗi dữ kiện có URL nguồn đáng tin cậy.
- [ ] Người rà soát đã ký xác nhận.

## Phê duyệt
- Người rà soát quyền: ____________________
- Người rà soát dữ kiện: ____________________
- Ngày kiểm tra: ____________________
- Mã/đường dẫn bằng chứng giấy phép: ____________________
- Quyết định: [ ] Chưa đạt  [ ] Đạt có điều kiện

**Mặc định của hệ thống: CHƯA ĐƯỢC CẤP QUYỀN — CHƯA ĐƯỢC PHÉP XUẤT BẢN.**
"""
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("README.md", "\n".join(readme) + "\n")
        bundle.writestr("script.md", export_content_markdown(export_job))
        bundle.writestr("rights-review.md", rights)
        for format_key in ("short", "long"):
            try:
                subtitles = export_content_srt(export_job, format_key)
            except ValueError:
                continue
            bundle.writestr(f"{format_key}.srt", subtitles)
    return safe_name + ".zip", archive.getvalue()


def export_content_markdown(job):
    """Render completed editorial drafts as a portable UTF-8 Markdown file."""
    result = job.get("result") or {}
    brief = result.get("editorial_brief", result)
    if not isinstance(brief, dict) or brief.get("status") != "draft_ready":
        raise ValueError("editorial_draft_not_available")
    formats = brief.get("separate_formats", {})
    lines = [
        "# BQI.P11 — Bản thảo nội dung",
        "",
        f"**Chủ đề:** {brief.get('topic', job.get('payload', {}).get('topic', 'Chưa đặt tên'))}",
        f"**Trạng thái:** {brief.get('publication_status', 'draft_only_not_scheduled')}",
        "",
        "> Bản thảo nội dung gốc. Phải kiểm chứng dữ kiện và xác minh quyền sử dụng tư liệu trước khi sản xuất/đăng.",
        ""
    ]
    for key, label in (("short", "Video ngắn (35–55 giây)"), ("long", "Video dài (3–5 phút)")):
        item = formats.get(key)
        if not item:
            continue
        lines.extend([f"## {label}", ""])
        lines.extend(f"- {line}" for line in item.get("narration", []))
        lines.extend(["", "**Kế hoạch cảnh:**"])
        lines.extend(f"- {scene}" for scene in item.get("scene_plan", []))
        for scene in item.get("scenes", []):
            lines.extend([
                "",
                f"### {scene.get('time', 'Chưa đặt thời gian')} — {scene.get('purpose', 'Cảnh')}",
                f"- Hình ảnh: {scene.get('visual', 'Chưa xác định')}",
                f"- Lời dẫn: {scene.get('voiceover', 'Chưa có')}",
                f"- Chữ màn hình: {scene.get('on_screen_text', 'Không có')}"
            ])
        lines.append("")
    lines.extend([
        "## Hướng dẫn sản xuất",
        "",
        f"- Giọng đọc: {brief.get('voiceover_direction', 'Chưa xác định')}",
        f"- Nguyên tắc nội dung: {brief.get('originality_rule', 'Viết nguyên bản')}",
        f"- Quyền tư liệu: {brief.get('media_rule', 'Chỉ dùng tư liệu có quyền hợp lệ')}",
        "- Kiểm chứng: BẮT BUỘC trước khi xuất bản.",
        "- Xuất bản: Chưa lên lịch; không tự động đăng."
    ])
    return "\n".join(lines) + "\n"


def export_trend_editorial_markdown(job):
    result = job.get("result") or {}
    if result.get("status") != "drafts_created" or not result.get("editorial_drafts"):
        raise ValueError("trend_editorial_export_not_available")
    lines = ["# BQI.P11 — CRO → CCO Editorial Pack", ""]
    for index, draft in enumerate(result["editorial_drafts"], 1):
        evidence = draft.get("trend_evidence") or {}
        lines.extend([f"## {index}. {draft.get('topic', 'Chưa đặt tên')}", "",
            f"- Nguồn: {evidence.get('source', 'Không rõ')}",
            f"- URL: {evidence.get('url', 'Không có')}",
            f"- Từ khóa: {', '.join(evidence.get('matched_terms', []))}",
            "- Quyền tư liệu: CHƯA ĐƯỢC CẤP", ""])
        for label, key in (("Video ngắn", "short"), ("Video dài", "long")):
            lines.extend([f"### {label}", ""])
            lines.extend(f"- {line}" for line in draft.get("separate_formats", {}).get(key, {}).get("narration", []))
        lines.extend(["", "Kiểm chứng bắt buộc; chưa được lên lịch đăng.", ""])
    return "\n".join(lines) + "\n"


def ai_content_brief(payload):
    """Generate a structured editorial draft only after explicit free-tier and per-run consent."""
    enabled = os.environ.get("BQI_AI_FREE_TIER_CONFIRMED", "").strip().lower() in {"1", "true", "yes"}
    if not enabled:
        raise RuntimeError("ai_free_tier_not_confirmed")
    if payload.get("confirm_free_ai_call") is not True:
        raise ValueError("explicit_ai_generation_confirmation_required")
    topic = str(payload.get("topic", "")).strip()
    if not topic or len(topic) > 240:
        raise ValueError("topic_required_or_too_long")
    raw_facts = payload.get("verified_facts", [])
    if not isinstance(raw_facts, list) or len(raw_facts) > 20:
        raise ValueError("verified_facts_invalid")
    facts = [str(item).strip()[:700] for item in raw_facts if str(item).strip()]
    raw_urls = payload.get("fact_check_source_urls", [])
    if isinstance(raw_urls, str):
        raw_urls = [raw_urls]
    if not isinstance(raw_urls, list) or len(raw_urls) > 20:
        raise ValueError("fact_check_source_urls_invalid")
    source_urls = []
    for value in raw_urls:
        parsed = urlparse(str(value).strip())
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            source_urls.append(str(value).strip())
    if facts and not source_urls:
        raise ValueError("source_urls_required_for_verified_facts")
    if not facts:
        facts = ["Chưa có dữ kiện được người dùng cung cấp và xác minh."]
    system_prompt = (
        "Bạn là biên tập viên tiếng Việt của BQI.P11. Viết lời dẫn nguyên bản, không sao chép "
        "lời thoại/kịch bản có bản quyền. CHỈ dùng dữ kiện được cung cấp; tuyệt đối không bịa "
        "tên nhân vật, tình tiết, ngày tháng, số liệu hoặc kết cục. Nếu thiếu dữ kiện, ghi rõ "
        "placeholder [CẦN KIỂM CHỨNG], không tự suy diễn. Không khẳng định đã xác minh nguồn. "
        "Trả về duy nhất JSON hợp lệ với các khóa: hook (string), short_narration (array string), "
        "long_narration (array string), short_scenes (array objects), long_scenes (array objects). "
        "Mỗi scene có time dạng MM:SS-MM:SS, purpose, visual, voiceover, on_screen_text. "
        "Video ngắn 4-6 cảnh khoảng 35-55 giây; video dài 5-8 cảnh khoảng 3-5 phút. "
        "Phân biệt dữ kiện với bình luận, dùng tiếng Việt tự nhiên, không giả giọng người thật."
    )
    prompt = json.dumps({
        "topic": topic, "audience": "Khán giả Việt Nam yêu thích giải trí Trung Quốc",
        "verified_facts_supplied_by_user": facts, "source_urls_supplied_by_user": source_urls,
        "required_output_language": "vi-VN",
    }, ensure_ascii=False)
    raw = ai_complete(prompt, system_prompt)
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        raise RuntimeError("ai_content_response_not_valid_json") from None
    if not isinstance(data, dict):
        raise RuntimeError("ai_content_response_invalid_shape")
    short_narration = data.get("short_narration")
    long_narration = data.get("long_narration")
    short_scenes = data.get("short_scenes")
    long_scenes = data.get("long_scenes")
    if not all(isinstance(items, list) and items for items in
               (short_narration, long_narration, short_scenes, long_scenes)):
        raise RuntimeError("ai_content_response_missing_sections")
    def validate_scenes(scenes, minimum, maximum, min_duration, max_duration):
        if not minimum <= len(scenes) <= maximum:
            raise RuntimeError("ai_content_scene_count_invalid")
        previous_end = -1
        for scene in scenes:
            if not isinstance(scene, dict):
                raise RuntimeError("ai_content_scene_invalid")
            match = re.fullmatch(r"\s*(\d{2}:\d{2})\s*-\s*(\d{2}:\d{2})\s*", str(scene.get("time", "")))
            if not match:
                raise RuntimeError("ai_content_scene_timestamp_invalid")
            def seconds(value):
                minutes, secs = map(int, value.split(":"))
                if secs > 59:
                    raise RuntimeError("ai_content_scene_timestamp_invalid")
                return minutes * 60 + secs
            start, end = map(seconds, match.groups())
            if start < previous_end or end <= start:
                raise RuntimeError("ai_content_scene_timeline_invalid")
            previous_end = end
            for key in ("purpose", "visual", "voiceover", "on_screen_text"):
                if not isinstance(scene.get(key), str) or not scene[key].strip():
                    raise RuntimeError("ai_content_scene_field_missing")
        if not min_duration <= previous_end <= max_duration:
            raise RuntimeError("ai_content_scene_duration_invalid")
        return scenes
    short_scenes = validate_scenes(short_scenes, 4, 6, 35, 55)
    long_scenes = validate_scenes(long_scenes, 5, 8, 180, 300)
    if not all(isinstance(x, str) and x.strip() for x in short_narration + long_narration):
        raise RuntimeError("ai_content_narration_invalid")
    return {
        "status": "draft_ready", "agent_id": "cco_ai", "topic": topic,
        "audience": "Khán giả Việt Nam yêu thích giải trí Trung Quốc",
        "format": "TikTok video", "hook": str(data.get("hook") or ""),
        "story_beats": ["Mở đầu", "Bối cảnh", "Nội dung có nguồn", "Tổng kết"],
        "voiceover_direction": "Tiếng Việt tự nhiên; không mô phỏng giọng diễn viên hoặc người thật.",
        "separate_formats": {
            "short": {"duration_seconds": "35-55", "aspect_ratio": "9:16",
                      "narration": short_narration, "scene_plan": [x["purpose"] for x in short_scenes], "scenes": short_scenes},
            "long": {"duration_minutes": "3-5", "aspect_ratio": "16:9",
                     "narration": long_narration, "scene_plan": [x["purpose"] for x in long_scenes], "scenes": long_scenes},
            "source_facts_provided": len(facts) if facts != ["Chưa có dữ kiện được người dùng cung cấp và xác minh."] else 0,
            "fact_check_required": True, "fact_check_verified_by_reviewer": False,
            "fact_check_source_urls": source_urls, "publishable": False,
            "publication_status": "draft_only_not_scheduled",
            "note": "AI tạo bản thảo; chưa xác minh độc lập dữ kiện, nguồn, quyền tư liệu hoặc bản xuất.",
        },
        "fact_check_required": True, "fact_check_verified_by_reviewer": False,
        "fact_check_source_urls": source_urls, "publishable": False,
        "publication_status": "draft_only_not_scheduled",
        "workflow_status": "ai_draft_needs_human_fact_and_rights_review",
        "ai_generated": True,
    }


def execute(job, store=None):
    if job["kind"] == "video_render":
        return render_vertical_video(job["payload"], job["id"])
    if job["kind"] == "tts_render":
        return synthesize_vipocket(job["payload"].get("text", ""), job["id"])
    if job["kind"] == "tts_render_donglao":
        return synthesize_donglao(job["payload"].get("text", ""), job["id"], job["payload"].get("voice_id"))
    if job["kind"] == "tts_render_vieneu":
        return synthesize_vieneu(job["payload"].get("text", ""), job["id"], job["payload"].get("voice_id", "Kim Thanh"))
    if job["kind"] == "tts_render_piper":
        return synthesize_piper(job["payload"].get("text", ""), job["id"], job["payload"].get("speaker_id", 0))
    if job["kind"] == "tiktok_upload_draft":
        payload = job["payload"]
        if store is None:
            raise RuntimeError("tiktok_store_required")
        if payload.get("user_confirmed_draft_upload") is not True or payload.get("quality_review_passed") is not True:
            raise RuntimeError("tiktok_upload_approval_required")
        video_path = Path(str(payload.get("video_path", ""))).resolve()
        if video_path.parent != OUTPUT_ROOT.resolve() or video_path.suffix.lower() != ".mp4" or not video_path.is_file():
            raise ValueError("tiktok_rendered_mp4_required")
        from tiktok_oauth import get_valid_access_token
        from tiktok_posting import upload_video_as_draft
        access_token = get_valid_access_token(store)
        def persist_upload_init(publish_id, video_size, chunk_count):
            store.update_result(job["id"], {
                "status": "upload_initialized",
                "publish_id": publish_id,
                "tiktok_status": "PROCESSING_UPLOAD",
                "video_size_bytes": video_size,
                "chunk_count": chunk_count,
                "posting_mode": "draft_upload_only",
                "publicly_posted": False,
            })
        return upload_video_as_draft(video_path, access_token, on_initialized=persist_upload_init)
    if job["kind"] == "ai_content_brief":
        return ai_content_brief(job["payload"])
    if job["kind"] == "ai_task":
        payload = job["payload"]
        return {"agent_id": payload.get("agent_id", "ceo"), "text": ai_complete(
            payload.get("prompt", ""),
            payload.get("system_prompt", "You are an operations analyst for BQI.P11. Be factual, concise, and never invent metrics or claim actions were completed."),
        )}
    if job["kind"] == "system_audit":
        return audit_company()
    if job["kind"] == "department_report":
        return department_report(job["payload"])
    if job["kind"] == "trend_research":
        return discover_trends(job["payload"].get("limit", 30))
    if job["kind"] == "trend_to_editorial":
        research = discover_trends(job["payload"].get("limit", 30))
        drafts = []
        for candidate in research.get("candidates", [])[:max(1, min(int(job["payload"].get("max_drafts", 5)), 10))]:
            brief = execute({"kind": "content_brief", "payload": {
                "topic": candidate.get("title", ""),
                "verified_facts": [],
                "audience": "Khán giả Việt Nam yêu thích giải trí Trung Quốc",
                "format": "TikTok video"
            }})
            brief["trend_evidence"] = {
                "source": candidate.get("source"),
                "url": candidate.get("url"),
                "published_at": candidate.get("published_at"),
                "matched_terms": candidate.get("matched_terms", []),
                "relevance_score": candidate.get("relevance_score"),
                "rights_status": candidate.get("rights_status", "research_only_no_media_rights_granted")
            }
            brief["workflow_status"] = "cco_draft_created_needs_fact_check_and_rights_review"
            drafts.append(brief)
        return {
            "status": "drafts_created" if drafts else ("no_eligible_trends" if research.get("status") == "completed" else "research_source_unavailable"),
            "agent_id": "cro_to_cco",
            "research_summary": {key: research.get(key) for key in ("status", "sources_checked", "sources_available", "candidate_count", "source_errors", "retrieved_at", "market")},
            "draft_count": len(drafts),
            "editorial_drafts": drafts,
            "publishable": False,
            "publication_status": "draft_only_not_scheduled",
            "note": "Chủ đề xu hướng chỉ là tín hiệu nghiên cứu; bản thảo không có dữ kiện cốt truyện đã xác minh và không có quyền sử dụng tư liệu."
        }
    if job["kind"] == "content_brief":
        payload = job["payload"]
        topic = str(payload.get("topic", "")).strip()
        if not topic:
            raise ValueError("topic_required")
        return {
            "status": "draft_ready",
            "agent_id": "cco",
            "topic": topic,
            "audience": payload.get("audience", "Khán giả Việt Nam yêu thích giải trí"),
            "format": payload.get("format", "TikTok video"),
            "hook": f"Bạn sẽ bất ngờ khi biết điều gì xảy ra với {topic}...",
            "story_beats": ["Mở đầu bằng tình huống gây tò mò", "Đẩy mâu thuẫn hoặc tình huống lên cao", "Kết thúc bằng điểm bất ngờ và lời mời thảo luận"],
            "voiceover_direction": "Tiếng Việt tự nhiên, nhịp kể linh hoạt, phân biệt giọng nhân vật; không đọc như máy.",
            "separate_formats": build_narration_drafts(topic, payload.get("verified_facts", [])),
            "fact_check_required": True,
            "originality_rule": "Viết lời dẫn và cấu trúc bình luận nguyên bản; không sao chép kịch bản hoặc lời thoại của nguồn.",
            "media_rule": "Chỉ sử dụng hình ảnh/video do BQI tự tạo hoặc có giấy phép phù hợp; xu hướng không đồng nghĩa với quyền sử dụng.",
            "publication_status": "draft_only_not_scheduled",
        }
    if job["kind"] == "content_pipeline":
        payload = job["payload"]
        topic = str(payload.get("topic", "")).strip()
        if not topic:
            raise ValueError("topic_required")
        brief = execute({"kind": "content_brief", "payload": {"topic": topic, "format": payload.get("format", "TikTok video"), "verified_facts": payload.get("verified_facts", [])}})
        rights = execute({"kind": "rights_review", "payload": payload.get("rights_evidence", {})})
        has_video_assets = bool(payload.get("video_asset_ids") or payload.get("video_asset_id"))
        has_audio_asset = bool(payload.get("audio_asset_id"))
        if has_video_assets != has_audio_asset:
            raise ValueError("video_and_audio_assets_must_be_provided_together")
        render = None
        quality = {"status": "pending_media", "publishable": False}
        if has_video_assets and has_audio_asset:
            render_payload = {
                "video_asset_ids": payload.get("video_asset_ids"),
                "video_asset_id": payload.get("video_asset_id"),
                "audio_asset_id": payload.get("audio_asset_id"),
            }
            render = render_vertical_video(render_payload, job["id"])
            quality = execute({"kind": "quality_review", "payload": {
                "render_job_id": job["id"],
                "script": brief.get("separate_formats", {}).get("short", {}).get("script", ""),
                "fact_check_verified_by_reviewer": payload.get("fact_check_verified_by_reviewer") is True,
                "fact_check_source_urls": payload.get("fact_check_source_urls", []),
                "audio_checked": payload.get("audio_checked") is True,
                "media_rights_cleared": payload.get("media_rights_cleared") is True,
                "rights_evidence": payload.get("rights_evidence", {}),
                "export_checked": payload.get("export_checked") is True,
            }})
        return {
            "status": "draft_ready_with_render" if render else "draft_ready_rights_blocked",
            "agent_id": "coo",
            "topic": topic,
            "editorial_brief": brief,
            "rights_gate": rights,
            "render": render,
            "quality_gate": quality,
            "publishable": False,
            "publication_status": "blocked_not_scheduled",
            "next_required_steps": (["Người có thẩm quyền xác minh giấy phép tư liệu", "Người duyệt kiểm chứng dữ kiện, âm thanh và bản xuất"] if render else ["Cung cấp cả video asset và audio asset để dựng MP4", "Cung cấp và xác minh giấy phép sử dụng tư liệu hoặc dùng tư liệu tự sản xuất", "Chạy kiểm định chất lượng trước khi lên lịch"]),
        }
    if job["kind"] == "rights_review":
        payload = job["payload"]
        fields = {
            "rights_owner": "Chủ sở hữu quyền",
            "license_scope": "Phạm vi giấy phép",
            "commercial_use": "Quyền sử dụng thương mại",
            "derivative_use": "Quyền biên tập/lồng tiếng/phái sinh",
            "territory": "Lãnh thổ được phép",
            "proof_reference": "Bằng chứng giấy phép/hợp đồng",
        }
        missing = [label for key, label in fields.items() if not str(payload.get(key, "")).strip()]
        return {
            "status": "manual_verification_required",
            "agent_id": "clo",
            "publishable": False,
            "missing_evidence": missing,
            "provided_fields": [label for key, label in fields.items() if str(payload.get(key, "")).strip()],
            "decision": "Không tự động cấp quyền. Người có thẩm quyền phải kiểm tra tính xác thực và điều khoản của bằng chứng.",
        }
    if job["kind"] == "quality_review":
        payload = job["payload"]
        try:
            render_report = inspect_rendered_video(payload.get("render_job_id", ""))
            render_verified = bool(render_report.get("passed"))
        except (ValueError, RuntimeError) as exc:
            render_report = {"passed": False, "error": str(exc)}
            render_verified = False
        fact_source_urls = payload.get("fact_check_source_urls", [])
        if isinstance(fact_source_urls, str):
            fact_source_urls = [fact_source_urls]
        valid_fact_sources = []
        if isinstance(fact_source_urls, (list, tuple)):
            for source_url in fact_source_urls:
                if not isinstance(source_url, str):
                    continue
                parsed = urlparse(source_url.strip())
                if parsed.scheme in {"http", "https"} and parsed.netloc:
                    valid_fact_sources.append(source_url.strip())
        rights_evidence = payload.get("rights_evidence") or {}
        if not isinstance(rights_evidence, dict):
            rights_evidence = {}
        required_rights_fields = ("rights_owner", "license_scope", "commercial_use", "derivative_use", "territory", "proof_reference")
        missing_rights_fields = [key for key in required_rights_fields if not str(rights_evidence.get(key, "")).strip()]
        checks = [
            {"name": "script_present", "passed": bool(str(payload.get("script", "")).strip())},
            {"name": "fact_check_confirmed_by_reviewer", "passed": payload.get("fact_check_verified_by_reviewer") is True},
            {"name": "fact_check_source_references_present", "passed": bool(valid_fact_sources)},
            {"name": "audio_checked_by_reviewer", "passed": payload.get("audio_checked") is True},
            {"name": "media_rights_cleared_by_authorized_reviewer", "passed": payload.get("media_rights_cleared") is True},
            {"name": "documented_media_license_evidence_complete", "passed": not missing_rights_fields},
            {"name": "actual_render_file_technical_qa", "passed": render_verified},
            {"name": "export_checked_by_reviewer", "passed": payload.get("export_checked") is True},
        ]
        return {
            "status": "passed" if all(item["passed"] for item in checks) else "blocked",
            "agent_id": "cqo",
            "publishable": all(item["passed"] for item in checks),
            "checks": checks,
            "render_technical_report": render_report,
            "rights_evidence_missing": missing_rights_fields,
            "rights_evidence_provided": [key for key in required_rights_fields if str(rights_evidence.get(key, "")).strip()],
            "failed_checks": [item["name"] for item in checks if not item["passed"]],
            "rule": "Chỉ đánh dấu đạt khi người duyệt xác nhận kiểm chứng dữ kiện kèm ít nhất một URL nguồn HTTP(S), có tệp MP4 thật đã qua ffprobe, xác nhận âm thanh/quyền và kiểm tra bản xuất.",
        }
    if job["kind"] == "growth_report":
        return {"status": "insufficient_data", "agent_id": "cmo", "message": "Chưa có dữ liệu hiệu suất video đủ điều kiện để đưa ra khuyến nghị định lượng.", "metrics": None}
    if job["kind"] == "revenue_report":
        return {"status": "insufficient_data", "agent_id": "cfo", "message": "Chưa có dữ liệu doanh thu/đơn hàng xác thực; không ước đoán doanh thu.", "revenue_vnd": None}
    raise ValueError("unsupported_task_type")

class Worker(threading.Thread):
    def __init__(self, store):
        super().__init__(name="bqi-task-worker", daemon=True)
        self.store = store
        self.stop_event = threading.Event()

    def run(self):
        while not self.stop_event.is_set():
            job = self.store.claim()
            if not job:
                self.stop_event.wait(2)
                continue
            try:
                result = execute(job, self.store)
                if job["kind"] == "tiktok_upload_draft" and isinstance(result, dict) and result.get("status") == "draft_upload_transfer_failed":
                    self.store.finish_failed(job["id"], result, "TikTok upload transfer interrupted; check remote status before retrying.")
                    logger.warning("task_partial_failure id=%s kind=%s publish_id=%s", job["id"], job["kind"], result.get("publish_id"))
                else:
                    self.store.finish(job["id"], result)
                    logger.info("task_completed id=%s kind=%s attempt=%s", job["id"], job["kind"], job["attempts"])
            except Exception as exc:
                # Log only sanitized exception text; never log prompts, API keys, or provider bodies.
                logger.error("task_failed id=%s kind=%s attempt=%s reason=%s", job["id"], job["kind"], job["attempts"], str(exc)[:160])
                transient_ai_errors = {
                    "ai_provider_connection_error", "ai_provider_http_error_429",
                    "ai_provider_http_error_500", "ai_provider_http_error_502",
                    "ai_provider_http_error_503", "ai_provider_http_error_504",
                }
                allow_retry = job["kind"] != "tiktok_upload_draft"
                if job["kind"] == "ai_content_brief":
                    allow_retry = str(exc) in transient_ai_errors
                self.store.fail(job, allow_retry=allow_retry)


class DailyScheduler(threading.Thread):
    """Queues low-cost deterministic governance tasks once per Vietnam calendar day."""
    def __init__(self, store, hour=9):
        super().__init__(name="bqi-daily-scheduler", daemon=True)
        from zoneinfo import ZoneInfo
        self.store = store
        self.timezone = ZoneInfo("Asia/Ho_Chi_Minh")
        self.hour = hour
        self.stop_event = threading.Event()

    def run(self):
        while not self.stop_event.is_set():
            local_now = datetime.now(self.timezone)
            if local_now.hour >= self.hour:
                day = local_now.date().isoformat()
                self.store.enqueue_scheduled(
                    f"daily:{day}:system_audit", "system_audit",
                    {"schedule": "daily", "scheduled_date": day, "agent_id": "cto"})
                self.store.enqueue_scheduled(
                    f"daily:{day}:department_report", "department_report",
                    {"schedule": "daily", "scheduled_date": day})
                self.store.enqueue_scheduled(
                    f"daily:{day}:trend_to_editorial", "trend_to_editorial",
                    {"schedule": "daily", "scheduled_date": day, "agent_id": "cro", "limit": 30, "max_drafts": 5})
            self.stop_event.wait(60)
