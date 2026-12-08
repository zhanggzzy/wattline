# Design: Freeform Spatial Allocation Canvas (Milestone M3 · v4.1)

## 1. Spatial Geometry vs Business Source of Truth

- Zero `canvas_nodes` or `canvas_edges` business tables: canvas nodes project live `resource_rooms`, `cluster_resources`, `machine_assignees`, `shared_users`, and M3's `work_tasks` / `resource_tasks`. Visual `(x, y, w, h)` layout preferences persist only in local browser `localStorage` with an `自动整理排版` reset.
- **Solid Room Frames (`0..1`)**: draggable header (and keyboard arrow nudge when selected/focused) translates the room together with its member machines (layout only); collision detection blocks overlapping two room frames.
- **Dashed Logical Cluster Frames (`0..M`)**: draggable/resizable freely across rooms and overlapping other cluster frames; dragging or resizing a cluster frame alone never silently mutates membership; out-of-frame members stay tethered by dashed SVG lines.
- **Canonical Machines**: every verified machine appears strictly once on the canvas even inside overlapping clusters.

## 2. Committed Lightweight Task Notes (Mandatory M3 Scope — Not Optional)

- **Migration (`v15 -> v16`)** adds two minimal advisory tables guarded by `verify_schema_invariants`:
  - `work_tasks(id TEXT PRIMARY KEY, title TEXT NOT NULL, note TEXT, owner_person_id INTEGER REFERENCES people(id) ON DELETE SET NULL, created_at INTEGER NOT NULL)` (`title` 1–60 chars, optional `note` <=120 chars).
  - `resource_tasks(resource_kind TEXT NOT NULL, resource_key TEXT NOT NULL, task_id TEXT NOT NULL REFERENCES work_tasks(id) ON DELETE CASCADE, PRIMARY KEY(resource_kind, resource_key, task_id)) WITHOUT ROWID`.
- **Strict Decoupling Boundaries**:
  - Attaching or detaching a task note **NEVER** modifies `machine_assignees` or `shared_users` (even when `owner_person_id` is set as a display-only reference contact).
  - Task notes are **decoupled from assignment registration history**: task mutations NEVER create, split, or close rows in `resource_assignment_spans` and do not alter `#schedule` timetable assignee tracks.
  - Task notes participate in `POST /api/allocations/batch` atomicity and `resource_change_log` (`field='tasks'`) for per-resource optimistic concurrency (`expected_resource_revision`) and audit traceability.
  - Task notes are NEVER exposed in Feishu alerts or `@` replies, and NEVER trigger job scheduling, process execution, SSH commands, queues, or permission tiers. Deleting a directory person clears only `work_tasks.owner_person_id` (`ON DELETE SET NULL`) and does not treat a display-only task contact as a blocking assignee reference.

## 3. Layout-Only vs Explicit Relation Mutation & Ambiguity Resolution

- **Layout-only (zero draft, zero HTTP, zero audit log)**: `🔒 仅移布局` lock mode, `Alt+drag`, dragging within the same container bounds, dragging a room/cluster frame, resizing frames, or arrow-key nudging.
- **Explicit business relation change (enters 50-step in-memory draft stack + bottom sticky save bar)**:
  - Crossing solid room border (unambiguous single-room update);
  - Dropping onto **2+ overlapping dashed cluster frames** (or crossing room + multiple clusters) triggers an **in-place overlap disambiguation popover** (`确认写入草稿` / `仅挪位置（不改归属）` / `取消回原位`);
  - Leaving a dashed cluster frame triggers an **in-place leave confirmation popover** (`仅挪位置保留集群` / `同时移出集群` / `取消回原位`);
  - Dragging a person token or task note onto a machine card (idempotent add; drops onto empty canvas or room/cluster background reject with red dashed feedback and zero draft change; `Esc` cancels mid-drag);
  - Explicit right-dock inspector checkboxes/selects (including quick-assigning a selected person or task to a machine), or keyboard **`M`** modal.

## 4. Unified Right Dock, Real Dialog Reuse, Concurrency, Keyboard & Narrow Screen

- **Unified Right Dock**: combines mode toggle, zoom/fit/auto-layout/lines, quick-add (`+ 机房/+ 集群/+ 机器/+ 人员/管理页`, reusing the repository's **real** `#group-dialog`, `#machine-dialog`, and `#people-dialog` — never prototype DOM IDs), draggable `人员池` / `任务便签` tabs, and selected-element inspector on the same right side.
- **Per-Resource Optimistic Concurrency**: `POST /api/allocations/batch` validates `expected_resource_revision` (`r{last_change_id}:{sha256_12}`) per touched resource inside one SQLite `BEGIN IMMEDIATE` transaction, writing M2 `resource_assignment_spans` (only for assignee/shared changes) and `resource_change_log` (for room/cluster/assignee/task-link changes). Unrelated device edits never block save (`200`); same-resource concurrent edits (including ABA) roll back atomically with `409 allocation_conflict` and per-item field diffs.
- **Keyboard Reachability & Explicit Layout Boundaries**:
  - **All key business tasks are 100% keyboard-accessible without a mouse**: `Tab` traverses machine cards, room headers, cluster tabs, right-dock people/task pool items, and inspector controls; **`Enter` / `Space`** selects any focused machine, room, cluster, person, or task (updating selection highlight, `aria-pressed`, SVG links, and right-dock inspector while preserving keyboard focus); focused/selected machines open the explicit assignment modal on **`M`** (restoring focus on close); right-dock inspector supports direct keyboard edits (including assigning a selected pool person or task directly into a machine's draft); `Cmd/Ctrl+Z` / `Cmd/Ctrl+Shift+Z` undo/redo; `Esc` cancels active drag/popover or clears selection.
  - **Keyboard layout nudging**: focused/selected machine cards, solid room headers (with member carry and collision guard), and dashed cluster tabs support arrow-key nudging (`20px` / `Shift` `60px`, layout-only, zero draft, focus preserved).
  - **Explicit non-equivalent spatial gestures**: freehand empty-stage panning and corner-handle frame resizing are pure visual-layout pointer gestures without pixel-level keyboard equivalents (zoom/reset/auto-layout buttons remain keyboard-accessible and no business operation depends on pan/resize).
- **Narrow Screen (`< 960 CSS px`)**: switches to grouped room cards + equivalent modal form (`>= 44x44 CSS px`, covering room, clusters, `0..N` people, and task notes) sharing the same draft stack and `409` conflict dialog.
