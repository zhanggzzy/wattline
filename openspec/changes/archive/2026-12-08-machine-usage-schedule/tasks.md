## 1. Assignment History Schema, Invariant Guard and Offline Rollback

- [x] 1.1 Add atomic M2 migration (`v14 -> v15`) creating `assignment_history_meta`, `resource_assignment_spans`, and `resource_change_log`, seeding existing live assignees and `Shared` markers with `start_known=0` idempotently across restarts, and extending `verify_schema_invariants` to reject any database at M2's `user_version` that lacks M2 tables (including any stray `0f5d26c` `v15` DB).
- [x] 1.2 Hook all machine/storage assignee, room, cluster, registration, rename, delete-person, and remove-node flows into shared transactional span and change-log writers.
- [x] 1.3 Run isolated offline backup/upgrade/reject/rollback verification (M1 fixture -> consistent backup -> M2 upgrade -> restart idempotency -> M1 rejects M2 DB -> restore backup to M1 and `v13` fixture rollback).

## 2. Read-Only Schedule API and Timetable UI (`#schedule`)

- [x] 2.1 Implement `GET /api/schedule/machines` returning clipped assignment spans, `tracking_enabled_at`, `archive_timezone`, current observation status/time, and independent observed anomaly intervals without reading cold `.jsonl.gz` archives.
- [x] 2.2 Implement the `#schedule` timetable grid, independent top anomaly track, multi-person parallel sub-lanes, unknown-start/untracked rendering, semantic list table toggle, `<= 730 CSS px` mobile cards (`>= 44x44 CSS px`), and direct jump links to `#device/<id>`.

## 3. Verification and Independent Review

- [x] 3.1 Verify migration idempotency, schema-invariant guard, multi-person parallel lanes, pre-tracking empty windows, person rename/delete snapshot retention, anomaly-vs-assignee independence, and formal line-chart preservation via pytest and Playwright.
- [x] 3.2 Complete independent review before syncing specs or archiving. (AN-349, reviewed candidate `42e8f467`)
