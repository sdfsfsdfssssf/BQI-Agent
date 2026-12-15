#!/usr/bin/env python3
"""BQI.P11 Cloud Workspace CLI. Python standard library only."""
import argparse
import json
import os
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = Path(os.environ.get("BQI_WORKSPACE_STATE", ROOT / "data" / "state.json"))
PROJECT = {"IDEA","RESEARCH","PLANNING","DESIGN","DEVELOPMENT","TESTING","DEBUGGING","OPTIMIZATION","DELIVERY","COMPLETED","ON HOLD"}
TASK = {"TODO","IN_PROGRESS","BLOCKED","IN_REVIEW","DONE"}
SEVERITY = {"CRITICAL","HIGH","MEDIUM","LOW"}

def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")

def validate(d):
    if d.get("schema_version") != 1:
        raise ValueError("Unsupported schema_version")
    if not isinstance(d.get("projects"), list) or not isinstance(d.get("issues"), list):
        raise ValueError("projects and issues must be arrays")
    seen = set()
    for p in d["projects"]:
        pid = p.get("project_id")
        if not pid or pid in seen: raise ValueError(f"Missing or duplicate project_id: {pid}")
        seen.add(pid)
        if p.get("status") not in PROJECT: raise ValueError(f"Invalid project status: {pid}")
        tids = set()
        for t in p.get("tasks", []):
            tid = t.get("task_id")
            if not tid or tid in tids: raise ValueError(f"Missing or duplicate task_id in {pid}")
            tids.add(tid)
            if t.get("status") not in TASK: raise ValueError(f"Invalid task status: {tid}")
            if t["status"] == "DONE" and not (t.get("acceptance_verified") is True and t.get("test_result") in {"PASS","NOT_REQUIRED"}):
                raise ValueError(f"Task cannot be DONE without verified acceptance and passing test: {tid}")
    for i in d["issues"]:
        if i.get("severity") not in SEVERITY: raise ValueError(f"Invalid issue severity: {i.get('issue_id')}")
        if i.get("status") == "CLOSED" and i.get("verification_status") != "PASS":
            raise ValueError(f"Issue cannot close without PASS verification: {i.get('issue_id')}")
    return True

def load(path=STATE):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    validate(d)
    return d

def save(d, path=STATE):
    validate(d)
    d["updated_at"] = now()
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)

def getp(d, pid):
    for p in d["projects"]:
        if p["project_id"] == pid: return p
    raise SystemExit("Project not found: " + pid)

def dashboard(d):
    ps=d["projects"]; ts=[t for p in ps for t in p.get("tasks",[])]; issues=d["issues"]
    print("# BQI.P11 CLOUD WORKSPACE\n")
    print("Updated:", d.get("updated_at","unknown"))
    print(f"Projects: {len(ps)} | Active: {sum(p['status'] not in {'COMPLETED','ON HOLD'} for p in ps)} | Completed: {sum(p['status']=='COMPLETED' for p in ps)}")
    print(f"Tasks: {len(ts)} | In progress: {sum(t['status']=='IN_PROGRESS' for t in ts)} | Blocked: {sum(t['status']=='BLOCKED' for t in ts)} | Done: {sum(t['status']=='DONE' for t in ts)}")
    print(f"Issues: {len(issues)} | Open: {sum(i.get('status')!='CLOSED' for i in issues)}")
    for p in ps:
        print(f"- {p['project_id']} | {p['status']} | {p.get('priority','MEDIUM')} | {p['name']}")
    print("\nNext actions:")
    for p in ps:
        for x in p.get("pending_tasks", p.get("next_actions", [])): print(f"- {p['project_id']}: {x}")
    print("\nEvidence note: project status is not proof of a successful build, test, media render or publication.")

def report(d, pid=None):
    projects = [getp(d,pid)] if pid else d["projects"]
    out = ["# BQI.P11 Workspace Report", "", f"Generated: {now()}", ""]
    for p in projects:
        out += [f"## {p['project_id']} — {p['name']}", "", f"- Status: {p['status']}", f"- Priority: {p.get('priority','MEDIUM')}", f"- Evidence: {p.get('evidence_level','NOT_RECORDED')}", "", p.get("description",""), "", "### Next actions"]
        out += [f"- {x}" for x in p.get("pending_tasks",p.get("next_actions",[]))] or ["- None recorded"]
        out += ["", "### Tasks"]
        out += [f"- [{t['status']}] {t['task_id']}: {t['name']}" for t in p.get("tasks",[])] or ["- No tasks"]
        out += [""]
    return "\n".join(out)

def main():
    ap=argparse.ArgumentParser(description="BQI.P11 Cloud Workspace manager")
    sp=ap.add_subparsers(dest="cmd",required=True)
    sp.add_parser("dashboard"); sp.add_parser("projects"); sp.add_parser("validate")
    q=sp.add_parser("show"); q.add_argument("project_id")
    q=sp.add_parser("report"); q.add_argument("--project")
    q=sp.add_parser("backup"); q.add_argument("--output",default="backups")
    q=sp.add_parser("restore"); q.add_argument("backup"); q.add_argument("--confirm",action="store_true")
    q=sp.add_parser("project-add"); q.add_argument("project_id"); q.add_argument("name"); q.add_argument("--description",required=True); q.add_argument("--status",choices=sorted(PROJECT),default="IDEA"); q.add_argument("--priority",choices=sorted(SEVERITY),default="MEDIUM")
    q=sp.add_parser("project-update"); q.add_argument("project_id"); q.add_argument("--status",choices=sorted(PROJECT)); q.add_argument("--priority",choices=sorted(SEVERITY))
    q=sp.add_parser("task-add"); q.add_argument("project_id"); q.add_argument("name"); q.add_argument("--role",default="Unassigned"); q.add_argument("--priority",choices=sorted(SEVERITY),default="MEDIUM"); q.add_argument("--acceptance",required=True)
    q=sp.add_parser("task-update"); q.add_argument("project_id"); q.add_argument("task_id"); q.add_argument("--status",choices=sorted(TASK)); q.add_argument("--test-result",choices=["PASS","FAIL","NOT_REQUIRED","NOT_RUN"]); q.add_argument("--acceptance-verified",choices=["yes","no"])
    q=sp.add_parser("milestone-add"); q.add_argument("project_id"); q.add_argument("name"); q.add_argument("--acceptance",required=True); q.add_argument("--status",choices=["PENDING","IN_PROGRESS","BLOCKED","DONE"],default="PENDING")
    q=sp.add_parser("issue-add"); q.add_argument("project_id"); q.add_argument("title"); q.add_argument("--severity",choices=sorted(SEVERITY),required=True); q.add_argument("--description",required=True)
    q=sp.add_parser("issue-close"); q.add_argument("issue_id"); q.add_argument("--verification",choices=["PASS","FAIL"],required=True); q.add_argument("--resolution",required=True)
    x=ap.parse_args()

    if x.cmd == "restore":
        if not x.confirm: raise SystemExit("Restore is destructive. Re-run with --confirm after taking a backup.")
        candidate=load(x.backup)
        save(candidate)
        print("Restored validated snapshot to", STATE); return
    d=load()
    if x.cmd=="dashboard": dashboard(d)
    elif x.cmd=="projects":
        for p in d["projects"]: print("\t".join([p["project_id"],p["status"],p.get("priority","MEDIUM"),p["name"]]))
    elif x.cmd=="validate": print(f"PASS: schema valid; {len(d['projects'])} projects; {sum(len(p.get('tasks',[])) for p in d['projects'])} tasks; {len(d['issues'])} issues")
    elif x.cmd=="show": print(json.dumps(getp(d,x.project_id),ensure_ascii=False,indent=2))
    elif x.cmd=="report":
        text=report(d,x.project)
        if x.project: print(text)
        else:
            out=ROOT/"reports"; out.mkdir(exist_ok=True); target=out/f"workspace-report-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.md"; target.write_text(text,encoding="utf-8"); print(target)
    elif x.cmd=="backup":
        out=Path(x.output); out.mkdir(parents=True,exist_ok=True); target=out/f"workspace-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
        shutil.copy2(STATE,target); load(target); print(target)
    elif x.cmd=="project-add":
        if any(p["project_id"]==x.project_id for p in d["projects"]): raise SystemExit("Project ID already exists")
        d["projects"].append({"project_id":x.project_id,"name":x.name,"description":x.description,"status":x.status,"priority":x.priority,"tasks":[],"milestones":[],"next_actions":[],"evidence_level":"NOT_VERIFIED"}); save(d); print("Created",x.project_id)
    elif x.cmd=="project-update":
        p=getp(d,x.project_id)
        if x.status: p["status"]=x.status
        if x.priority: p["priority"]=x.priority
        save(d); print("Updated",x.project_id)
    elif x.cmd=="task-add":
        p=getp(d,x.project_id); tid="TASK-"+uuid.uuid4().hex[:8].upper()
        p.setdefault("tasks",[]).append({"task_id":tid,"name":x.name,"assigned_role":x.role,"priority":x.priority,"status":"TODO","dependencies":[],"acceptance_criteria":x.acceptance,"acceptance_verified":False,"test_result":"NOT_RUN","created_at":now()})
        save(d); print(tid)
    elif x.cmd=="task-update":
        p=getp(d,x.project_id); t=next((t for t in p.get("tasks",[]) if t["task_id"]==x.task_id),None)
        if not t: raise SystemExit("Task not found")
        if x.status: t["status"]=x.status
        if x.test_result: t["test_result"]=x.test_result
        if x.acceptance_verified: t["acceptance_verified"]=x.acceptance_verified=="yes"
        save(d); print("Updated",t["task_id"],t["status"])
    elif x.cmd=="milestone-add":
        p=getp(d,x.project_id); mid="M-"+uuid.uuid4().hex[:8].upper()
        p.setdefault("milestones",[]).append({"milestone_id":mid,"name":x.name,"acceptance":x.acceptance,"status":x.status,"created_at":now()}); save(d); print(mid)
    elif x.cmd=="issue-add":
        getp(d,x.project_id); iid="BUG-"+uuid.uuid4().hex[:8].upper()
        d["issues"].append({"issue_id":iid,"project_id":x.project_id,"title":x.title,"severity":x.severity,"description":x.description,"status":"OPEN","verification_status":"NOT_VERIFIED","created_at":now()}); save(d); print(iid)
    elif x.cmd=="issue-close":
        i=next((i for i in d["issues"] if i["issue_id"]==x.issue_id),None)
        if not i: raise SystemExit("Issue not found")
        if x.verification!="PASS": raise SystemExit("Cannot close: verification must PASS")
        i.update(status="CLOSED",verification_status="PASS",resolution=x.resolution,closed_at=now()); save(d); print("Closed",i["issue_id"])

if __name__=="__main__":
    try: main()
    except (ValueError, AssertionError, json.JSONDecodeError) as exc:
        print("ERROR:",exc,file=sys.stderr); sys.exit(2)
