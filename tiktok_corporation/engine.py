from __future__ import annotations
import json
import os
import logging
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from ai_provider import complete as ai_complete

ROOT = Path(__file__).resolve().parent
logger = logging.getLogger("bqi.worker")
DB_PATH = os.environ.get("BQI_DB_PATH", "/tmp/bqi_tiktok_jobs.sqlite3")
LOCK = threading.RLock()
AGENTS = [
    {"id":"ceo","title":"AI CEO","department":"Executive","capabilities":["system_audit","department_report","ai_task"],"state":"provider_dependent"},
    {"id":"coo","title":"AI COO","department":"Operations","capabilities":["department_report"],"state":"orchestrator_stub"},
    {"id":"cto","title":"AI CTO","department":"Technology","capabilities":["system_audit"],"state":"orchestrator_stub"},
    {"id":"cro","title":"AI CRO","department":"Research","capabilities":["trend_research"],"state":"offline"},
    {"id":"cco","title":"AI CCO","department":"Editorial","capabilities":["content_brief"],"state":"offline"},
    {"id":"clo","title":"AI CLO","department":"Rights & Compliance","capabilities":["rights_review"],"state":"offline"},
    {"id":"cqo","title":"AI CQO","department":"Quality","capabilities":["quality_review"],"state":"offline"},
    {"id":"cmo","title":"AI CMO","department":"Growth","capabilities":["growth_report"],"state":"offline"},
    {"id":"cfo","title":"AI CFO","department":"Finance","capabilities":["revenue_report"],"state":"offline"},
]

def now():
    return datetime.now(timezone.utc).isoformat()

class JobStore:
    def __init__(self, path=DB_PATH):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL,
                status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 3, result TEXT,
                error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            )""")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    def enqueue(self, kind, payload):
        if kind not in {"system_audit", "department_report", "ai_task"}:
            raise ValueError("unsupported_task_type")
        job_id = uuid.uuid4().hex[:12]
        stamp = now()
        with LOCK, self.connect() as db:
            db.execute("INSERT INTO jobs(id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,'queued',?,?)",
                       (job_id, kind, json.dumps(payload, ensure_ascii=False), stamp, stamp))
        return self.get(job_id)

    def get(self, job_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return self.serialize(row) if row else None

    def list(self, limit=50):
        with self.connect() as db:
            rows = db.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (min(max(int(limit),1),100),)).fetchall()
        return [self.serialize(row) for row in rows]

    @staticmethod
    def serialize(row):
        item = dict(row)
        item["payload"] = json.loads(item["payload"])
        item["result"] = json.loads(item["result"]) if item["result"] else None
        return item

    def claim(self):
        with LOCK, self.connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 1").fetchone()
            if not row:
                return None
            changed = db.execute("UPDATE jobs SET status='running',attempts=attempts+1,updated_at=? WHERE id=? AND status='queued'",
                                 (now(), row["id"])).rowcount
            if not changed:
                return None
            return self.get(row["id"])

    def finish(self, job_id, result):
        with LOCK, self.connect() as db:
            db.execute("UPDATE jobs SET status='completed',result=?,error=NULL,updated_at=? WHERE id=?",
                       (json.dumps(result, ensure_ascii=False), now(), job_id))

    def fail(self, job):
        attempts = job["attempts"]
        status = "queued" if attempts < job["max_attempts"] else "failed"
        delay = min(2 ** attempts, 30)
        with LOCK, self.connect() as db:
            db.execute("UPDATE jobs SET status=?,error=?,updated_at=? WHERE id=?",
                       (status, "Task execution failed; retry policy applied.", now(), job["id"]))
        if status == "queued":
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

def execute(job):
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
                result = execute(job)
                self.store.finish(job["id"], result)
                logger.info("task_completed id=%s kind=%s attempt=%s", job["id"], job["kind"], job["attempts"])
            except Exception as exc:
                # Log only sanitized exception text; never log prompts, API keys, or provider bodies.
                logger.error("task_failed id=%s kind=%s attempt=%s reason=%s", job["id"], job["kind"], job["attempts"], str(exc)[:160])
                self.store.fail(job)
