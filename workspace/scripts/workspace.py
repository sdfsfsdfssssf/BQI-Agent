#!/usr/bin/env python3
"""BQI.P11 Workspace CLI: standard-library only; JSON is canonical state."""
import argparse,json,os,uuid
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
STATE=Path(os.environ.get("BQI_WORKSPACE_STATE",ROOT/"data"/"state.json"))
PROJECT={"IDEA","RESEARCH","PLANNING","DESIGN","DEVELOPMENT","TESTING","DEBUGGING","OPTIMIZATION","DELIVERY","COMPLETED","ON HOLD"}
TASK={"TODO","IN_PROGRESS","BLOCKED","IN_REVIEW","DONE"}
SEVERITY={"CRITICAL","HIGH","MEDIUM","LOW"}
def now(): return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
def validate(d):
    assert d.get("schema_version")==1
    assert isinstance(d.get("projects"),list) and isinstance(d.get("issues"),list)
    seen=set()
    for p in d["projects"]:
        assert p["project_id"] not in seen; seen.add(p["project_id"])
        assert p["status"] in PROJECT
        tids=set()
        for t in p.get("tasks",[]):
            assert t["task_id"] not in tids; tids.add(t["task_id"])
            assert t["status"] in TASK
            if t["status"]=="DONE":
                assert t.get("acceptance_verified") is True
                assert t.get("test_result") in {"PASS","NOT_REQUIRED"}
    for i in d["issues"]:
        assert i["severity"] in SEVERITY
        if i["status"]=="CLOSED": assert i.get("verification_status")=="PASS"
def load():
    d=json.loads(STATE.read_text(encoding="utf-8")); validate(d); return d
def save(d):
    validate(d); d["updated_at"]=now(); STATE.parent.mkdir(parents=True,exist_ok=True)
    tmp=STATE.with_suffix(".tmp"); tmp.write_text(json.dumps(d,ensure_ascii=False,indent=2)+"\n",encoding="utf-8"); tmp.replace(STATE)
def getp(d,pid):
    for p in d["projects"]:
        if p["project_id"]==pid:return p
    raise SystemExit("Project not found: "+pid)
def dashboard(d):
    ps=d["projects"]; ts=[t for p in ps for t in p.get("tasks",[])]; issues=d["issues"]
    print("# BQI.P11 CLOUD WORKSPACE\n")
    print("Updated:",d.get("updated_at","unknown"))
    print("Projects:",len(ps),"Active:",sum(p["status"] not in {"COMPLETED","ON HOLD"} for p in ps),"Completed:",sum(p["status"]=="COMPLETED" for p in ps))
    print("Tasks:",len(ts),"In progress:",sum(t["status"]=="IN_PROGRESS" for t in ts),"Blocked:",sum(t["status"]=="BLOCKED" for t in ts),"Done:",sum(t["status"]=="DONE" for t in ts))
    print("Open issues:",sum(i["status"]!="CLOSED" for i in issues),"Critical open:",sum(i["severity"]=="CRITICAL" and i["status"]!="CLOSED" for i in issues))
    for p in ps: print("-",p["project_id"],p["name"],p["status"],p["priority"])
    print("Next actions:")
    for p in ps:
        for x in p.get("pending_tasks",[]): print("-",p["project_id"],x)
    print("User decisions:")
    for p in ps:
        for x in p.get("user_decisions_required",[]): print("-",p["project_id"],x)
def main():
    a=argparse.ArgumentParser(); s=a.add_subparsers(dest="cmd",required=True)
    s.add_parser("dashboard"); s.add_parser("projects")
    q=s.add_parser("show"); q.add_argument("project_id")
    q=s.add_parser("task-add"); q.add_argument("project_id"); q.add_argument("name"); q.add_argument("--role",default="Unassigned"); q.add_argument("--priority",default="MEDIUM"); q.add_argument("--acceptance",required=True)
    q=s.add_parser("task-update"); q.add_argument("project_id"); q.add_argument("task_id"); q.add_argument("--status",choices=sorted(TASK)); q.add_argument("--test-result",choices=["PASS","FAIL","NOT_REQUIRED"]); q.add_argument("--acceptance-verified",choices=["yes","no"])
    q=s.add_parser("issue-add"); q.add_argument("project_id"); q.add_argument("title"); q.add_argument("--severity",choices=sorted(SEVERITY),required=True); q.add_argument("--description",required=True)
    q=s.add_parser("issue-close"); q.add_argument("issue_id"); q.add_argument("--verification",choices=["PASS","FAIL"],required=True); q.add_argument("--resolution",required=True)
    x=a.parse_args(); d=load()
    if x.cmd=="dashboard": dashboard(d)
    elif x.cmd=="projects":
        for p in d["projects"]: print(p["project_id"],p["status"],p["priority"],p["name"],sep="\t")
    elif x.cmd=="show": print(json.dumps(getp(d,x.project_id),ensure_ascii=False,indent=2))
    elif x.cmd=="task-add":
        p=getp(d,x.project_id); tid="TASK-"+uuid.uuid4().hex[:8].upper()
        p.setdefault("tasks",[]).append({"task_id":tid,"name":x.name,"assigned_role":x.role,"priority":x.priority,"status":"TODO","dependencies":[],"acceptance_criteria":x.acceptance,"acceptance_verified":False,"test_result":"NOT_RUN","created_at":now()})
        p.setdefault("pending_tasks",[]).append(tid+": "+x.name); save(d); print(tid)
    elif x.cmd=="task-update":
        p=getp(d,x.project_id); t=next((t for t in p.get("tasks",[]) if t["task_id"]==x.task_id),None)
        if not t: raise SystemExit("Task not found")
        if x.status:t["status"]=x.status
        if x.test_result:t["test_result"]=x.test_result
        if x.acceptance_verified:t["acceptance_verified"]=x.acceptance_verified=="yes"
        save(d); print("Updated",t["task_id"],t["status"])
    elif x.cmd=="issue-add":
        bid="BUG-"+uuid.uuid4().hex[:8].upper(); d["issues"].append({"issue_id":bid,"project_id":x.project_id,"title":x.title,"severity":x.severity,"description":x.description,"status":"OPEN","verification_status":"NOT_VERIFIED","created_at":now()}); save(d); print(bid)
    elif x.cmd=="issue-close":
        i=next((i for i in d["issues"] if i["issue_id"]==x.issue_id),None)
        if not i: raise SystemExit("Issue not found")
        if x.verification!="PASS": raise SystemExit("Cannot close: verification must PASS")
        i.update(status="CLOSED",verification_status="PASS",resolution=x.resolution,closed_at=now()); save(d); print("Closed",i["issue_id"])
if __name__=="__main__":main()
