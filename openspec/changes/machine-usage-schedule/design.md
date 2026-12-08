# Design: Machine Usage Schedule (Milestone M2 · v4.1)

## 1. Persistence Model & Version Alignment (Hard Prerequisite for M3)

- **Schema version**: `v14 -> v15` (from published v13 through M1). `verify_schema_invariants` MUST assert all three M2 tables exist on every startup so a retired `0f5d26c` `v15` DB can never masquerade as a valid M2 database.
- `assignment_history_meta(id=1, tracking_enabled_at)`: records UTC ms `T_enable` idempotently.
- `resource_assignment_spans`: records `(resource_kind, resource_key, entry_kind, person_id ON DELETE SET NULL, person_name_snapshot, started_at, start_known, observed_baseline_at, ended_at, end_reason, source_via, actor_login, batch_id)` with partial unique indexes on active spans.
  - Pre-existing live `machine_assignees` and `shared_users` are seeded on upgrade with `start_known=0, started_at=NULL, observed_baseline_at=T_enable` so start times are never fabricated.
  - `ON DELETE SET NULL` + `person_name_snapshot` preserves `machine-registry` deletion of unused people while displaying `{name}（已移出名单）` on historical timetable blocks.
  - Strictly decoupled from M3 Task Notes: attaching or removing a task note NEVER opens, splits, or closes rows in `resource_assignment_spans`.
- `resource_change_log`: records every assignee, room, cluster (and in M3, task-link) mutation across forms, resource management, and M3 canvas; its per-resource `MAX(id)` directly backs M3's `expected_resource_revision` optimistic concurrency token without adding extra tables.

## 2. Timetable UI & Strict Separation from Monitoring Charts

- Route `#schedule` (default `本周 7 天`, `近 24 小时`, custom dates, timezone badge following `archive_timezone`).
- Each machine row renders: (a) machine identity + direct jump to `#device/<id>` (formal line charts), (b) independent current observation status + timestamp + active alert link, and (c) time grid containing a slim top **Observed Anomaly Track** (amber/red striped intervals from persisted alerts/observation faults) above **parallel multi-person assignment sub-lanes** (non-green palette, yellow dashed left edge for `start_known=0`, hatched untracked zone before `T_enable`, blank grid for unassigned without claiming hardware idle).
- Strictly excludes wattage, CPU/GPU averages, coverage metrics, personal usage rankings, and cold-archive preparation jobs.
- Provides a one-click accessible semantic list table and `<= 730 CSS px` stacked schedule cards (`>= 44x44 CSS px` touch targets).
