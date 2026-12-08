# Proposal

## Why

AN-308 / AN-350, approved design AN-348 v4.1 and independent design review AN-347.

Operators do not want a heavy per-machine wattage or utilization statistics panel (and explicitly do not track who consumed how many watts). Instead, they need a timetable-like Usage Schedule view (`#schedule`) that clearly shows machine × time × registered assignees (including multi-person parallel spans, unassigned slots, and unknown-start migration baselines) alongside an independent observable anomaly track, while keeping all existing Wattline line charts in Overview and Machine/GPU detail views. This milestone is also the mandatory persistence prerequisite (`v14 -> v15`) for M3's freeform allocation canvas.

## What Changes

- Add atomic M2 schema tables (`assignment_history_meta`, `resource_assignment_spans`, `resource_change_log`) on top of the approved M1 schema baseline (`v14 -> v15`), guarded by `verify_schema_invariants` so no colliding version number can skip table creation, recording assignment intervals starting from `T_enable` without fabricating pre-tracking history.
- Add the timetable-like `#schedule` Usage Schedule view (`本周 7 天` default, `近 24 小时`, custom/pre-tracking range, and semantic list table) showing multi-person parallel tracks, unassigned gaps, `start_known=0` baseline markers, removed-person name snapshots, and an independent top anomaly strip sourced from persisted alert/observation intervals.
- Explicitly omit personal wattage, CPU/GPU utilization summaries, coverage panels, and cold-archive gzip decompression from `#schedule`; link every machine row directly to its existing Machine Detail page (`#device/<id>`) where formal multi-metric and per-GPU line charts remain preserved.

## Capabilities

### New Capabilities
- `usage-schedule`: Timetable-oriented machine usage schedule combining assignment span history and independent observed anomaly strips, with honest migration baseline semantics and direct navigation to existing monitoring charts.

### Modified Capabilities
- None. Existing overview and machine/GPU line chart contracts remain unchanged.

## Impact

- Hard dependency: requires M1 (`v14`). Mandatory prerequisite for M3 (`freeform-allocation-canvas`).
- Adds three SQLite tables (`v14 -> v15` / `v16 -> v17`); zero changes to existing `.jsonl.gz` cold archive format; zero synchronous gzip decompression on `#schedule`.
- Rollback to M1 (or `v13`) requires stopping the service (and rolling back M3 if deployed) and restoring the pre-upgrade SQLite backup, verified offline via isolated synthetic fixtures.
