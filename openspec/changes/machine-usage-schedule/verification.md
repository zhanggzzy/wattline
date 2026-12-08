# AN-350 M2 verification

The parent checkpoint is M1 `4c31296d9e34e4e736b09d97671baa5852cea3b7`,
starting from published main `1de6557c624cbd1a631d38d68f9f2df6d5ca1620`.
The local checkpoint commit is identified by
`AN-350 M2: record assignment history and show the usage timetable`.
Use `git diff 4c31296 <M2-checkpoint>` for the M2 implementation diff.
Only the proposed v14 → v15 lineage was implemented.

| Command | Observed result | Exit |
| --- | --- | ---: |
| `.venv/bin/python -m pytest -q --tb=short` | 133 prior tests passed, one TestClient deprecation | 0 |
| `.venv/bin/python -m pytest -q tests/test_schedule.py --tb=short` | 3 passed, including overlap/rename/removal, baseline error and DST | 0 |
| `.venv/bin/python openspec/changes/machine-usage-schedule/verify-upgrade.py` | Actual archived v14 code seeded multi-person and Shared records. v15 migration seeded unknown starts once. v14 rejected v15 and reopened its restored backup. Published v13 rollback was verified at M1. | 0 |
| `.venv/bin/python tools/planning_browser_smoke.py` | Live in-process synthetic API. Parallel lanes, separate alert strip, pre-tracking dates, 390/320px fit, existing machine detail chart. | 0 |
| `node --check wattline/static/{monitor,groups,schedule}.js` (each file) and `node tools/test_i18n.cjs` | Syntax clean, 531 messages and placeholders verified | 0 |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate machine-usage-schedule --strict` | Valid | 0 |
| `git diff --check` and `git diff --cached --check` | No whitespace issues | 0 each |

The M1 full browser checks exercised overview, machine and single-card
time series. M2 adds its own navigation check and does not modify those
renderers or data paths. M1 regression checks are repeated on the final
candidate. The anomaly track uses the existing persisted alert intervals,
whose lifetime is independent of assignment spans. The timetable does not
start archive jobs or infer history before tracking. No real service,
deployment, SSH, or Feishu connection was used. Independent review is open.

Exact M2 checkpoint: `c75027054dd8a4c60225a8a57a8b30e0ff53a349`.
The complete final regression run is in
`../freeform-allocation-canvas/verification.md`.
