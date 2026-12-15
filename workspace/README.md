# BQI.P11 CLOUD WORKSPACE — GitHub persistence layer

This directory is the version-controlled canonical workspace for project state. It uses JSON and Python standard library only.

## Commands
```bash
python workspace/scripts/workspace.py dashboard
python workspace/scripts/workspace.py projects
python workspace/scripts/workspace.py show BQI-001
python workspace/scripts/workspace.py task-add BQI-001 "Verify Douyin intake" --role "QA Agent" --acceptance "Two distinct Douyin source artifacts exist and pass manifest validation"
python workspace/scripts/workspace.py task-update BQI-001 TASK-XXXXXXXX --status IN_PROGRESS
python workspace/scripts/workspace.py issue-add BQI-001 "Describe bug" --severity HIGH --description "Reproduction and observed behavior"
python workspace/scripts/workspace.py issue-close BUG-XXXXXXXX --verification PASS --resolution "Fix verified by regression test"
```

A task cannot be marked DONE unless acceptance is verified and its test result is PASS or NOT_REQUIRED. An issue cannot be closed unless verification_status is PASS.

## Cloud persistence
Canonical state: `workspace/data/state.json`. Git commits preserve history and support restore by reverting or checking out an earlier commit. This integration is isolated on `workspace/cloud-persistence-v1`; it does not alter `main`. GitHub Actions validates the schema and guard rules.

BQI-001 tracks the existing BQI-Agent repository. Existing workflows are not treated as proof that source intake, MP4 rendering, or YouTube publishing has succeeded.
