# Design: Shared Machine Operations (Milestone M1 · v4.1)

## 1. Implementation Baseline Gate, Schema Collision Handling & Linear Milestones (`M1 -> M2 -> M3`)

Read-only inspection of the fixed repository on `2026-12-08` shows two distinct schema lineages:
- **Published mainline (`origin/main` = `1de6557c624cbd1a631d38d68f9f2df6d5ca1620`)**: `SCHEMA_VERSION = 13` (no `machine_claims`, no `feishu_*` tables; matches deployed `<= v13` user instances).
- **Unpushed local candidate (`HEAD` = `0f5d26ce7d921ab375251e62d1c65f4cee933b26`, ahead 4 commits `d140980..0f5d26c`)**: `SCHEMA_VERSION = 15` (`v14` creates `machine_claims` and `machine_claim_audit`; `v15` creates `feishu_channel`, `feishu_delivery`, `feishu_seen`).

AN-350 selects Path A exclusively. Start from checked remote baseline `1de6557c624cbd1a631d38d68f9f2df6d5ca1620`. The old AN-310 commits and six planning edits are preserved on local backup `8dd6e47d4eb4c6afaa151463298319f21c79711b`. Apply `v13 → 14` (M1 Feishu), `v14 → 15` (M2 assignment history), then `v15 → 16` (M3 notes). Reject retired claim layouts, do not upgrade them.

### Mandatory No-Silent-Skip Structural Verification (`prepare_schema`)
- **Forbidden pattern**: `if version == SCHEMA_VERSION: return` without inspecting `sqlite_master`. If a stray `0f5d26c` `v15` database (containing `machine_claims` + `feishu_*` but zero M2 tables) were opened by a Path A `v15` binary, a version-only shortcut would silently skip creating M2 tables.
- **Required startup invariant (`verify_schema_invariants`)**: Every startup MUST query `sqlite_master`:
  1. Reject any database whose `user_version` is unsupported (`> SCHEMA_VERSION` or unrecognized).
  2. Under Path A, fail fast with `sqlite3.DatabaseError` if retired candidate tables (`machine_claims`, `machine_claim_audit`) exist at any version (`v14`/`v15`/`v16`), instructing restore from a `v13` backup rather than silently continuing or auto-dropping.
  3. After migration (and whenever `version == SCHEMA_VERSION`), assert that every required table and index for `SCHEMA_VERSION` is present (`feishu_channel`, `feishu_delivery`, `feishu_seen` at M1; plus M2 history tables at M2; plus `work_tasks`, `resource_tasks` at M3). Missing any required table raises `sqlite3.DatabaseError` immediately.

## 2. Unified `0..N` Assignees & Consolidated Resource Management (Formal DOM Contract vs Prototype)

- **Single source of truth**: `people`, `machine_assignees`, and legacy compatibility table `shared_users`. Zero added registration status columns or badges.
- **Authoritative repository DOM contracts (prototype IDs are NOT contracts)**:
  - Implementation MUST reuse `wattline/static/index.html`, `monitor.js`, and `groups.js`:
    - **`#machine-dialog`** (`#machine-form`): Create mode (`!host`) displays `#machine-connection` and upgrades `#registration-user` in place from `<select name="resource_user">` to the `0..N` native checkbox-chip picker (`>= 44x44 CSS px` on narrow screens). Edit mode (`host`) keeps `#machine-connection` and `#registration-user` hidden, preserves `#machine-assignment-section` (`[data-edit-assignees]` -> `#assignee-dialog`) so general settings saves never overwrite independently edited assignees, and keeps `[data-remove-machine]` -> **`#remove-dialog`** explicit secondary confirmation.
    - **`#assignee-dialog`**: Removes `<select id="assignee-mode">` and `<option value="legacy">`; supports `0..N` native checkbox chips, live `#assignee-count`, `#assignee-clear`, `#assignee-manage` (`#people-dialog`), and explicit survival/replacement of legacy `Shared`.
    - **`#group-dialog`** (`#group-form`, `groups.js`): Preserves create/edit fields (including `idle_memory_tolerance_mib` policy) AND existing delete mode (`#group-delete-preview` displaying group name, `group_delete_unlinks` notice, and affected member list, default-focused `#group-cancel`, and explicit `#group-save` confirming `DELETE` with `{"confirm": true}`). Instant deletion without preview/confirmation is prohibited.
  - Offline design prototype HTML files and PNGs demonstrate equivalent UX only; their simplified IDs or subsets MUST NOT override the repository's real dialog contracts.
- `PUT /api/machines/{m}/assignees` and `PUT /api/storage/{id}/assignees` accept canonical `{"person_ids": [...]}` (`0..N`) and relax `mode="person"` to `1..N`, while keeping read-only derived `assignment_mode="legacy"` when `len(assigned_users) > 1` so existing API clients remain compatible.
- Global navigation contains five top-level entries (`总览`, `告警中心`, `使用安排`, `分配画布`, `资源管理`) on desktop and a five-button `>= 44x44 CSS px` top bar on narrow screens (`<= 730 CSS px`). Legacy "Groups and people" is upgraded in place to "Resource management" (`#manage`) with four type tabs (`机房 | 逻辑集群 | 机器 | 人员`); no separate global people tab exists.

## 3. Compatibility, Security & Offline Rollback Verification

- Loopback bind + Tailscale Serve HTTPS + strict `Origin` check (`403` on mismatch); OpenSSH collection and reuse unchanged; Feishu channels disabled by default with owner-only offline JSON and restart fail-fast.
- Offline rollback verification uses isolated synthetic temporary directories and `git archive 1de6557c624cbd1a631d38d68f9f2df6d5ca1620` (never real user data): seed real `v13` fixture with hot/cold archive -> backup -> upgrade to M1 -> verify data/cold-archive bytes, required tables, and candidate-origin fail-fast guard -> verify `v13` binary rejects upgraded DB -> restore pre-upgrade backup -> verify `v13` reopens cleanly.
