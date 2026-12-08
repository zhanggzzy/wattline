# Proposal

## Why

AN-308 / AN-350, approved design AN-348 v4.1 and independent design review AN-347.

Teams sharing Linux and Windows GPU/CPU machines in a private Tailnet need a single server instance with unified `0..N` machine assignees, consolidated four-type resource management (rooms, logical clusters, machines, people without duplicate global tabs), optional minimal SSH login history, and opt-in Feishu sustained alerts and redacted group queries. Existing multi-person records, legacy `Shared` markers, OpenSSH polling, existing `#machine-dialog` / `#group-dialog` / `#remove-dialog` contracts, and all formal Wattline line charts must remain intact.

At design time (read-only repo inspection on 2026-12-08), `origin/main` sits at `1de6557c624cbd1a631d38d68f9f2df6d5ca1620` (`SCHEMA_VERSION = 13`), while the local fixed repo `HEAD` sits 4 unpushed commits ahead at `0f5d26ce7d921ab375251e62d1c65f4cee933b26` (`SCHEMA_VERSION = 15`: retired AN-310 candidate `v14 = CLAIM_SCHEMA` + `v15 = FEISHU_SCHEMA`). AN-350 authorizes implementation on Path A. The baseline gate is recorded in verification.md. No real-data migration is part of this work.

## What Changes

- Define a mandatory pre-implementation baseline gate distinguishing `origin/main` (`1de6557`, `v13`) from the unpushed local AN-310 candidate (`0f5d26c`, `v15`). Authorized **Path A** preserves `0f5d26c` and the six pre-existing planning edits on a local backup branch and starts from `1de6557` (`v13 -> v14`). Path B is excluded. Replace blind `if version == SCHEMA_VERSION: return` with structural table-invariant verification so mismatched or retired-candidate databases can never silently skip table creation.
- Preserve local loopback launch as default and add a single-instance Tailnet server deployment mode backed by local SQLite WAL and strict HTTPS `Origin` validation, without creating a separate application account/role hierarchy.
- Remove the UI single-assignee gate and upgrade the repository's real `#assignee-dialog` and `#machine-dialog` (`#registration-user` in create mode; keeping `#machine-assignment-section -> #assignee-dialog` and `[data-remove-machine] -> #remove-dialog` intact in edit mode) in place with a unified `0..N` checkbox-chip picker; introduce no new "registered/unregistered" entity column or badge; retain read-only derived `assignment_mode="legacy"` for `2+` assignees and legacy `Shared` survival.
- Consolidate the existing "Groups and people" (`#manage`) page into a single four-tab "Resource management" entry covering rooms, logical clusters, machines, and people with no duplicate global tabs, reusing the real `#machine-dialog` enrollment/edit flow and real `#group-dialog` (`#group-delete-preview` + explicit `confirm: true`) deletion flow.
- Add opt-in normalized `ssh_login_feeds` inspection (disabled by default, never reading raw auth logs) and opt-in Feishu sustained webhook alerts plus outbound long-connection group `@` replies returning only derived redacted labels (`已登记` / `共享` / `未登记`).
- Establish the strict linear milestone chain `M1 (shared-machine-operations) -> M2 (machine-usage-schedule, hard prerequisite for M3) -> M3 (freeform-allocation-canvas, including committed lightweight Task Notes)`.

## Capabilities

### New Capabilities
- `server-access`: Single-instance Tailnet server deployment, explicit HTTPS `Origin` protection, same-privilege operator access without a secondary account system, and startup schema-origin / structural invariant verification.
- `machine-usage`: Advisory `0..N` usage display derived strictly from the assignee set, non-green per-GPU idle badges, and optional normalized SSH session feeds.
- `feishu-notifications`: Opt-in sustained alert webhook delivery and whitelisted group `@` registration queries using derived redacted labels and offline owner-only JSON configuration.

### Modified Capabilities
- `machine-registry`: Allow `0..N` assignees for both new and existing resources, upgrade real `#assignee-dialog` and create-mode `#registration-user` in place while preserving edit-mode `#machine-assignment-section` and `#remove-dialog`, preserve legacy `Shared` and read-only `assignment_mode="legacy"` API compatibility.
- `resource-groups`: Consolidate rooms, logical clusters, machines, and people under one `#manage` resource management entry reusing real `#machine-dialog` enrollment and preserving real `#group-dialog` member preview and explicit confirmation on deletion without duplicate global tabs.

## Impact

- SQLite schema advances `v13 -> v14` (Feishu outbox/dedup tables only; no claim tables or registration status column). Old candidate databases are rejected, never altered.
- Existing overview Room/Cluster 24h charts, machine 7-day trends, archive analysis, and per-GPU trend views remain untouched.
- Backward-compatible API payloads (`person_id`, `shared`, `person_ids`, read-only `assignment_mode="legacy"`); rollback to `v13` requires stopping the service and restoring a consistent pre-upgrade backup (to be verified with isolated synthetic fixtures).
