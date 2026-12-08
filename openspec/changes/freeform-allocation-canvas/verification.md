# AN-350 v4.1 candidate verification

## Local commits

- Inputs: AN-348 v4.1 design, delta drafts and offline prototype, AN-347 independent design review, and AN-308 approval. The prototype supplied interaction references, not production DOM or data.
- Fetched published base: `1de6557c624cbd1a631d38d68f9f2df6d5ca1620`. `git ls-remote --exit-code origin refs/heads/main` returned the same SHA (exit 0).
- Superseded AN-310 candidate and six existing planning edits: `backup/an-350-an-310-pre-v41`, `8dd6e47d4eb4c6afaa151463298319f21c79711b`. The binary planning diff matched the original. Local main did not move.
- M1 `shared-machine-operations`: `4c31296d9e34e4e736b09d97671baa5852cea3b7`.
- M2 `machine-usage-schedule`: `c75027054dd8a4c60225a8a57a8b30e0ff53a349`.
- M3 tested product: `32e71eea64d98b8494a21a704f2f12aa51334bc1`.
  `git diff --stat 1de6557..32e71ee`: 66 files, +4786/−149.
  `git diff 1de6557..32e71ee` is the tested code and planning diff.
  The subsequent commit records evidence and checkboxes only.

## Verification run

| Actual command (from repository root) | Result | Exit |
| --- | --- | ---: |
| `.venv/bin/python -m pytest -q` | 140 passed, one existing TestClient deprecation | 0 |
| `.venv/bin/python tools/browser_smoke.py` | Chromium fixture coverage of room/cluster 24h charts, machine/focus and per-GPU trends, archives, existing dialogs and narrow layouts. No uncaught page errors. Synthetic corrupt archive deliberately exercised EOF handling. | 0 |
| `.venv/bin/python tools/resource_browser_smoke.py` | Resource CRUD, confirmation, verified sources, 24h charts, layered settings and SSH reuse UI | 0 |
| `.venv/bin/python tools/planning_browser_smoke.py` | In-process API: parallel spans, anomaly strip, pre-tracking dates, original detail chart, required pointer overlap preview/cancel, keyboard nudge, invalid and valid note drops, undo/redo, task-only persistence, conflict dialog, five 44px navigation entries and narrow edit focus at 390/320px | 0 |
| `node --check wattline/static/<name>.js` (monitor, groups, schedule, allocation, locales) | No syntax errors | 0 each |
| `node tools/test_i18n.cjs` | 590 paired keys | 0 |
| `.venv/bin/python openspec/changes/shared-machine-operations/verify-legacy-rollback.py` | Actual published v13 → v16 preserved registry, hot/warm/cold data. Prior code refused v16 and reopened its backup. Actual retired v14/v15 layouts refused with no layout/version changes. | 0 |
| `.venv/bin/python openspec/changes/machine-usage-schedule/verify-upgrade.py` at the M2 checkpoint | Actual v14 → v15 → v14, unknown starts and Shared/multi-person seeding once, prior binary rejection and restore | 0 |
| `.venv/bin/python openspec/changes/freeform-allocation-canvas/verify-upgrade.py` | Actual v15 → v16 → v15, note linking left assignment spans unchanged, previous binary rejection and restore | 0 |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate <change-id> --strict` for each change | Valid | 0 each |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate --all --strict` | 15 passed, 0 failed | 0 |
| `git diff --check`, `git diff --cached --check`, `git diff --check 1de6557..32e71ee` | Clean | 0 each |

Backend tests also verify transaction rollback on invalid references,
unrelated edits versus same-resource/ABA conflicts, all-source room and
cluster clearing, and nulling a task-only directory reference. Feishu tests
use fake delivery and synthetic SDK events. Migration scripts use the
recorded local Git objects to reconstruct prior binaries.

## Compatibility and remaining gates

Path A only. Valid published data upgrades additively to v16 without changing
the cold archive format. Restore the whole pre-upgrade data directory and
previous configuration to roll back. A retired AN-310 database is refused
and must not be used as an upgrade source. The AGENTS file was unmodified
in Git and the local runtime injection remains unstaged.

No live Tailnet authorization, SSH target, Feishu tenant, instance, multi-host
load, or non-Chromium UI was tested. Pointer-only pan and resize do not
change relationships, and the relationship editor is usable without them.
This is executor verification, not independent review. The changes remain
active for AN-349 review and Mika's integration. No push, PR, archive, shared
preview server, or instance deployment was performed.
