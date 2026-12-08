## 1. Pre-Start Baseline Gate and Schema Collision Guard

- [x] 1.1 Verify fixed-repo HEAD, fetched origin/main, empty index and worktree, preserve the old AN-310 candidate and six prior planning edits, and record authorized Path A in verification.md.
- [x] 1.2 Implement `verify_schema_invariants` inside `wattline/history_schema.py` so startup never blindly returns on `version == SCHEMA_VERSION`, always asserts required tables/indexes exist, and fails fast with `sqlite3.DatabaseError` on retired AN-310 candidate `machine_claims` tables (Path A) or missing required tables (both paths).
- [x] 1.3 Run isolated offline backup/upgrade/reject/rollback verification against `git archive 1de6557` (`v13` seed with hot ticks & cold `.jsonl.gz`, consistent backup, M1 upgrade, candidate-DB collision test, `v13` rejection, and backup restore) without touching real user data.

## 2. Server Mode and Security Boundaries

- [x] 2.1 Validate loopback bind, Tailscale Serve HTTPS proxy assumptions, and strict HTTPS `Origin` enforcement (`403` on cross-origin write).
- [x] 2.2 Retain existing OpenSSH collection and Linux connection reuse defaults without installing remote agents.

## 3. Unified `0..N` Assignees and Consolidated Resource Management

- [x] 3.1 Update backend registration and assignee schemas/endpoints to accept `0..N` `person_ids`, relax `mode="person"` to `1..N`, keep legacy `Shared` survival, and preserve read-only derived `assignment_mode="legacy"` for `2+` assignees.
- [x] 3.2 Upgrade real `#assignee-dialog` and create-mode `#registration-user` inside real `#machine-dialog` (`wattline/static/index.html`, `monitor.js`) in place to the unified `0..N` native checkbox-chip picker (removing `#assignee-mode`, `<option value="legacy">`, and `<select name="resource_user">`), while preserving edit-mode `#machine-assignment-section -> #assignee-dialog` isolation and `[data-remove-machine] -> #remove-dialog` confirmation. Do not treat prototype DOM IDs as implementation contracts.
- [x] 3.3 Upgrade `#manage` into the unified four-type Resource Management entry (`rooms | clusters | machines | people`), removing duplicate global group/people tabs, reusing real `#machine-dialog` for machine creation/editing, and preserving real `#group-dialog` (`#group-delete-preview` member list + default-focused cancel + `confirm: true`) for room and cluster deletion.
- [x] 3.4 Add `<= 730 CSS px` five-item narrow navigation and verify `>= 44x44 CSS px` touch targets for all added/replaced narrow controls.

## 4. Optional SSH Session Evidence and Feishu Channels

- [x] 4.1 Implement opt-in normalized `ssh_login_feeds` loader (`extra='forbid'`, `0600` regular file, zero raw auth-log reading) and four-state machine detail card.
- [x] 4.2 Implement/re-verify Feishu sustained alert webhook outbox (M1 schema) and outbound long-connection group `@` replies using derived redacted labels (`已登记`/`共享`/`未登记`) with fail-fast offline JSON validation.

## 5. Verification and Independent Review

- [x] 5.1 Run `pytest -q`, `node --check wattline/static/monitor.js`, `node --check wattline/static/groups.js`, `node tools/test_i18n.cjs`, offline migration/rollback checks, synthetic Playwright browser checks (`B1–B5`, `N1–N3`, `K1–K2`, `F1–F5`, including `#machine-dialog` create/edit isolation and `#group-dialog` delete preview/confirmation), `openspec validate --strict`, and `git diff --check`.
- [x] 5.2 Complete independent cross-model review before syncing specs or archiving. (AN-349, reviewed candidate `42e8f467`)
