## 1. Committed Task Notes Schema, Shared Domain Commands and Batch Concurrency API

- [x] 1.1 Enforce M2 schema prerequisite (`v15`) at startup, add atomic M3 migration (`v15 -> v16`) creating `work_tasks` and `resource_tasks`, extend `verify_schema_invariants` to assert all M1+M2+M3 tables exist on every startup, and expose per-resource `resource_revision` (`r{last_change_id}:{sha256_12}`) in `/api/snapshot`.
- [x] 1.2 Extract shared transactional domain commands (`apply_resource_assignees`, `apply_resource_room`, `apply_resource_clusters`, `apply_resource_tasks`) and update multi-source canonical machine writes so clearing a room or removing a cluster updates all verified linked sources; guarantee `apply_resource_tasks` never alters `machine_assignees`, `shared_users`, `resource_assignment_spans`, or Feishu replies, and triggers zero SSH/job execution.
- [x] 1.3 Implement `POST /api/allocations/batch` (covering room, clusters, assignees, and committed task-note links) with per-resource `expected_resource_revision` checks, atomic rollback, `409 allocation_conflict` (with `changed_fields`, `overlapping_fields`, and `is_aba`), and unified `resource_change_log` writes (writing `resource_assignment_spans` strictly for assignee/shared mutations).
- [x] 1.4 Implement Task Notes CRUD API (`GET/POST/PUT/DELETE /api/tasks`) with strict input bounds (`title` 1–60 chars, `note` <=120 chars, optional display-only `owner_person_id ON DELETE SET NULL`).
- [x] 1.5 Run isolated offline M2 -> M3 migration and rollback verification (M2 seed -> consistent backup -> M3 upgrade -> verify task notes CRUD/links & decoupling -> verify M2 rejects M3 DB -> restore M2 backup cleanly).

## 2. Freeform Spatial Canvas UI, Unified Right Dock and Keyboard/Narrow Equivalents (`#allocate`)

- [x] 2.1 Build the 2D pan/zoom freeform canvas with draggable/resizable solid room frames (non-overlapping collision guard), draggable/resizable cross-room/overlapping dashed logical cluster frames, and canonical machine nodes.
- [x] 2.2 Build the unified right dock (mode switch, view tools, quick-add reusing the repository's real `#group-dialog` with delete preview, real `#machine-dialog`, and real `#people-dialog` — not prototype DOM IDs — plus draggable `人员池` / `任务便签` pools and explicit selected inspector).
- [x] 2.3 Implement layout-only vs relation-change detection, in-place overlap disambiguation popover, leave-cluster confirmation popover, person/task drag-to-machine and invalid-drop rejection, `Esc` mid-drag cancel, 50-step Undo/Redo, bottom sticky draft bar, and `409` side-by-side resolution dialog.
- [x] 2.4 Implement full desktop keyboard business reachability (`Tab` traversal, `Enter`/`Space` selection across machines/rooms/clusters/people pool/task pool with preserved focus and inspector sync, `M` explicit assignment modal with focus return, pool-inspector keyboard assign to machine, arrow-key layout nudge with room collision guard, `Cmd/Ctrl+Z`) and `< 960 CSS px` narrow-screen grouped cards + equivalent allocation form (`>= 44x44 CSS px`).

## 3. Verification and Independent Review

- [x] 3.1 Verify drag semantics, committed task-note drag/edit decoupling from assignees and schedule spans, overlap disambiguation, layout-only lock, invalid drops, unrelated `200` vs same-resource/ABA `409`, multi-source sync, form/canvas/schedule parity, keyboard-only business + nudge + pool selection tests, offline M3 rollback, and 390px/320px narrow screens via pytest and Playwright.
- [x] 3.2 Complete independent review before syncing specs or archiving. (AN-349, reviewed candidate `42e8f467`)
