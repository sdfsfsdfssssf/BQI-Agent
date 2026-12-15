# Autonomous Workflow

1. Resolve the target project from the request; if ambiguous, ask one concise question.
2. Read the project index and the project's PROJECT_STATE.md.
3. Check relevant source files and latest available artifacts; do not rely on stale summaries alone.
4. Convert the request into tasks with acceptance criteria, dependencies, and assigned role.
5. Execute all safe, authorized work that current tools support.
6. Run available checks. Distinguish executed tests from proposed tests.
7. Update task, issue, decision, test, changelog, and project state records.
8. Regenerate the dashboard with `python workspace/scripts/workspace.py dashboard`.
9. Report what changed, evidence, tests run/not run, blockers, and next action.

Do not claim background work continues after the current tool session unless an actual scheduler/automation was configured and verified.
