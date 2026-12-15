# BQI.P11 CLOUD WORKSPACE — project control plane

This is the version-controlled project registry and management CLI for BQI.P11. Canonical state lives in `workspace/data/state.json`. It uses Python's standard library only; no paid database or service is required.

## Quick start
Run from the repository root:
```bash
python workspace/scripts/workspace.py dashboard
python workspace/scripts/workspace.py projects
python workspace/scripts/workspace.py validate
python workspace/scripts/workspace.py show BQI-001
python workspace/scripts/workspace.py report
python workspace/scripts/workspace.py report --project BQI-001
```

## Manage projects and work
```bash
python workspace/scripts/workspace.py project-add BQI-006 "New project" --description "Scope and objective"
python workspace/scripts/workspace.py project-update BQI-002 --status DEVELOPMENT
python workspace/scripts/workspace.py task-add BQI-001 "Verify Douyin intake" --role "QA Agent" --acceptance "Two distinct source artifacts and manifests pass validation"
python workspace/scripts/workspace.py task-update BQI-001 TASK-XXXXXXXX --status IN_PROGRESS
python workspace/scripts/workspace.py milestone-add BQI-001 "Source intake" --acceptance "Evidence and intake artifacts verified"
python workspace/scripts/workspace.py issue-add BQI-001 "Describe bug" --severity HIGH --description "Reproduction and observed behavior"
python workspace/scripts/workspace.py issue-close BUG-XXXXXXXX --verification PASS --resolution "Fix verified by regression test"
```

A task cannot be marked DONE unless acceptance is verified and its test result is PASS or NOT_REQUIRED. An issue cannot be closed unless verification_status is PASS.

## Backup and restore
```bash
python workspace/scripts/workspace.py backup --output backups
python workspace/scripts/workspace.py restore backups/workspace-YYYYMMDDTHHMMSSZ.json --confirm
```
Restore replaces the active canonical state. Always create a backup first and inspect the target snapshot. JSON is validated before it is written.

## Registered projects
See [PROJECT_INDEX.md](PROJECT_INDEX.md). The registry includes BQI-001 through BQI-005 imported from the supplied v3.0 archive. Their status/evidence labels are historical context unless independently revalidated.

## Cloud persistence and release safety
Git commits preserve history and support rollback. Integration is isolated on `workspace/cloud-persistence-v1`; it does not alter `main`. Draft PR #11 is the review boundary. Do not merge without owner approval.

The workspace is an administrative control plane, not a continuously running cloud server. It does not prove source download, rendering or upload. BQI-001's Douyin intake, MP4 production and YouTube publication require their own artifacts and checks. Public upload remains an explicit owner-triggered action.

This repository is public: never commit credentials, OAuth tokens, private customer data or personal secrets.
