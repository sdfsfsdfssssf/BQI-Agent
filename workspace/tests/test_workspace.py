import importlib.util,json,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[1]
S=P/"scripts"/"workspace.py"
spec=importlib.util.spec_from_file_location("workspace",S); w=importlib.util.module_from_spec(spec); spec.loader.exec_module(w)
class WorkspaceTests(unittest.TestCase):
 def test_state_schema(self): w.validate(json.loads((P/"data"/"state.json").read_text(encoding="utf-8")))
 def test_done_requires_acceptance_and_test(self):
  d={"schema_version":1,"projects":[{"project_id":"P","status":"DEVELOPMENT","tasks":[{"task_id":"T","status":"DONE","test_result":"NOT_RUN","acceptance_verified":False}]}],"issues":[]}
  with self.assertRaises(AssertionError):w.validate(d)
 def test_issue_close_requires_pass(self):
  d={"schema_version":1,"projects":[],"issues":[{"severity":"HIGH","status":"CLOSED","verification_status":"NOT_VERIFIED"}]}
  with self.assertRaises(AssertionError):w.validate(d)
 def test_verified_closed_issue(self):
  w.validate({"schema_version":1,"projects":[],"issues":[{"severity":"LOW","status":"CLOSED","verification_status":"PASS"}]})
if __name__=="__main__":unittest.main()
