import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "workspace.py"
sys.path.insert(0, str(SCRIPT.parent))
import workspace

class WorkspaceTests(unittest.TestCase):
    def test_initial_state_schema_validates(self):
        workspace.validate({"schema_version":1,"projects":[],"issues":[]})

    def test_task_cannot_be_done_without_acceptance_and_test(self):
        d={"schema_version":1,"projects":[{"project_id":"X","status":"IDEA","tasks":[{"task_id":"T","status":"DONE","acceptance_verified":False,"test_result":"PASS"}]}],"issues":[]}
        with self.assertRaises(ValueError): workspace.validate(d)

    def test_issue_cannot_close_without_verification(self):
        d={"schema_version":1,"projects":[],"issues":[{"issue_id":"I","severity":"HIGH","status":"CLOSED","verification_status":"NOT_VERIFIED"}]}
        with self.assertRaises(ValueError): workspace.validate(d)

    def test_issue_closed_with_pass(self):
        d={"schema_version":1,"projects":[],"issues":[{"issue_id":"I","severity":"HIGH","status":"CLOSED","verification_status":"PASS"}]}
        self.assertTrue(workspace.validate(d))

    def test_backup_and_restore_round_trip(self):
        with tempfile.TemporaryDirectory() as td:
            state=Path(td)/"state.json"
            backup=Path(td)/"backup.json"
            payload={"schema_version":1,"projects":[{"project_id":"BQI-001","name":"test","status":"IDEA","tasks":[]}],"issues":[]}
            state.write_text(json.dumps(payload),encoding="utf-8")
            backup.write_text(json.dumps(payload),encoding="utf-8")
            self.assertEqual(workspace.load(backup)["projects"][0]["project_id"],"BQI-001")

    def test_duplicate_project_ids_rejected(self):
        d={"schema_version":1,"projects":[{"project_id":"X","status":"IDEA"},{"project_id":"X","status":"IDEA"}],"issues":[]}
        with self.assertRaises(ValueError): workspace.validate(d)

if __name__ == "__main__":
    unittest.main()
