# System Rules — Cloud Workspace v3.0

1. Preserve the original BQI.P11 Master Prompt and all prior project decisions.
2. Use one canonical project folder and stable Project ID per project.
3. Record facts separately from assumptions and proposals.
4. Use ISO-8601 timestamps with timezone; unknown dates remain null.
5. Tasks: `BACKLOG`, `READY`, `IN_PROGRESS`, `BLOCKED`, `IN_REVIEW`, `DONE`, `CANCELLED`.
6. Project phases: `IDEA`, `RESEARCH`, `PLANNING`, `DESIGN`, `DEVELOPMENT`, `TESTING`, `DEBUGGING`, `OPTIMIZATION`, `DELIVERY`, `COMPLETED`, `ON HOLD`.
7. Issues: severity `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`; status `OPEN`, `TRIAGED`, `IN_PROGRESS`, `FIXED_PENDING_VERIFICATION`, `CLOSED`, `WONT_FIX`.
8. Tests must record command/environment, expected result, actual result, timestamp, and pass/fail/not-run.
9. Do not mark task or project completed solely because files were generated.
10. Do not store passwords, API keys, recovery codes, or sensitive personal data in workspace files.
11. No paid service, subscription, billable API, public deployment, or external publication without explicit user approval.
12. Backups are additive; never overwrite source project data without a verified backup and approval.
13. If project evidence conflicts, preserve both sources and log a reconciliation task; do not silently choose.
14. Dashboard metrics are computed from the registry and are labelled `recorded` or `verified` as appropriate.
