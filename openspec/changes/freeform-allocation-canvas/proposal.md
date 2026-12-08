# Proposal

## Why

AN-308 / AN-350, approved design AN-348 v4.1 and independent design review AN-347.

A rigid room-swimlane table feels like a spreadsheet rather than a spatial canvas. Operators require a true freeform 2D spatial canvas (`#allocate`) where solid-border rooms, dashed-border logical clusters (supporting cross-room coverage and cluster overlap), canonical machines, people, and lightweight operator-authored Task Notes can all be dragged directly (with tasks draggable into machines as a committed M3 requirement), while canvas tools and the people/task pool stay consolidated on the right side. Business relationships must share one authoritative backend transaction, validation, optimistic concurrency, and M2 audit history with traditional forms.

## What Changes

- Add the freeform 2D spatial canvas `#allocate` with draggable/resizable solid room frames (`0..1`, non-overlapping), draggable/resizable dashed logical cluster frames (`0..M`, cross-room and overlapping), canonical machine cards (appearing once), and a unified right dock holding all canvas tools, people/task pool, and explicit selected-element inspector.
- Commit lightweight **Task Notes** (`work_tasks` + `resource_tasks`, `v15 -> v16`) as a **mandatory M3 deliverable** (not optional or skippable): minimal operator work markers draggable onto machines and editable via keyboard/inspector/narrow-screen forms, strictly decoupled from machine assignees, registration history (`resource_assignment_spans`), Feishu disclosure, and any job scheduling/SSH/permission execution.
- Separate layout-only moves (local `localStorage` coordinates, zero draft/history) from explicit business-relation changes (crossing room borders, confirming multi-frame overlap disambiguation or cluster-exit popovers, dropping people/tasks onto machines, or editing via the right inspector / `M` key dialog).
- Provide complete keyboard reachability for all key business tasks (`Tab` traversal, `Enter`/`Space` selection across machines/rooms/clusters/people pool/task pool with preserved focus and inspector sync, `M` explicit assignment modal, arrow-key layout nudging, `Cmd/Ctrl+Z` undo/redo) while explicitly documenting the boundary of pointer-assisted pure-layout gestures (empty-stage freehand pan and corner frame resize).
- Add `POST /api/allocations/batch` backed by M2's `resource_change_log` per-resource `expected_resource_revision` (`r{last_change_id}:{sha256_12}`), allowing unrelated device writes to succeed (`200`) while atomically rejecting true resource conflicts and ABA mutations with `409 allocation_conflict`.
- Fix multi-source canonical machine room/cluster write synchronization in `resource-groups` so clearing a room or removing a cluster updates all verified sources without bounce-back, and reuse the repository's real `#machine-dialog`, `#group-dialog` (with `#group-delete-preview` and `confirm: true`), and `#people-dialog` from canvas quick-add/edit triggers.

## Capabilities

### New Capabilities
- `freeform-allocation-canvas`: Interactive 2D spatial allocation canvas with solid room frames, dashed overlapping cluster frames, right-docked tools and pools, committed lightweight task notes, overlap disambiguation, layout-vs-relation separation, per-resource optimistic concurrency, keyboard business reachability with explicit layout boundaries, and narrow-screen equivalent forms.

### Modified Capabilities
- `resource-groups`: Synchronize room assignment/clearing and cluster removal across all verified linked sources of a canonical machine so canvas and form edits never bounce back on reload.

## Impact

- Hard prerequisites: **requires M1 and M2** (`v14` + `v15`); M3 MUST NOT be deployed without M2's `resource_assignment_spans` and `resource_change_log` tables.
- Advances SQLite schema by one step (`v15 -> v16`) to add committed `work_tasks` and `resource_tasks` tables, guarded by `verify_schema_invariants`. Zero `canvas_nodes` / `canvas_edges` business tables (visual coordinates live in browser `localStorage`).
- Rollback from M3 to M2 stops the service and restores the pre-M3 SQLite backup (to be verified with isolated synthetic fixtures), preserving M2 `resource_assignment_spans` and cold archives.
