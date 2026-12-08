# AN-350 M1 verification

## Path A baseline gate

On 2026-12-08, the fixed checkout was on local `main` at
`0f5d26ce7d921ab375251e62d1c65f4cee933b26` (4 commits ahead, no index edits).
`git fetch origin` exited 0 and `git rev-parse HEAD origin/main` verified
`1de6557c624cbd1a631d38d68f9f2df6d5ca1620` as the fetched base. The working
tree contained six AN-308 planning edits plus the local AGENTS runtime block.
The six files were staged by name and committed locally on
`backup/an-350-an-310-pre-v41` as
`8dd6e47d4eb4c6afaa151463298319f21c79711b`. Reconstructing the six-file patch
from the backup commit and comparing with the original binary diff via
`cmp` exited 0. `git show :AGENTS.md` had no runtime block, and the working
copy checksum was unchanged after normal `git switch --no-track -c
feature/an-350-v4.1 1de6557c624cbd1a631d38d68f9f2df6d5ca1620`. The only
tracked uncommitted edit immediately after the switch was that runtime block.

Path A is the only implemented lineage: v13 (published base), v14 (M1),
v15 (M2), v16 (M3). Retired AN-310 claims layouts are not a supported upgrade
source. No push, service deployment, or real data access is involved.

## v14 implementation checkpoint

| Command | Result | Exit |
| --- | --- | ---: |
| `.venv/bin/python -m pytest -q` on the clean published baseline | 107 passed, one existing TestClient deprecation | 0 |
| `.venv/bin/python -m pytest -q --tb=short` | 133 passed, one TestClient deprecation | 0 |
| `.venv/bin/python openspec/changes/shared-machine-operations/verify-legacy-rollback.py` | Published v13 seeding, v14 upgrade, exact cold file bytes, hot/warm data, rejection by v13, restore, retired candidate v14/v15 rejection | 0 |
| `node --check wattline/static/monitor.js` and `node --check wattline/static/groups.js` | No syntax errors | 0 each |
| `node tools/test_i18n.cjs` | 505 message keys and placeholders verified | 0 |
| `.venv/bin/python tools/browser_smoke.py` | Synthetic API, double-space chip names, details and per-GPU trends, overview trends, historical analysis; no page errors | 0 |
| `.venv/bin/python tools/resource_browser_smoke.py` | Resource enrollment, groups, layered configuration and confirmation, responsive layout, SSH reuse controls | 0 |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate shared-machine-operations --strict` | Valid | 0 |
| `git diff --check` and `git diff --cached --check` | No whitespace issues | 0 each |

Base is the published SHA above. The M1 checkpoint commit message is
`AN-350 M1: private team workbench and multi-person registration`. Use
`git diff 1de6557 <M1-checkpoint>` for actual changes. The raw synthetic
browser and pytest logs remain in the ignored local evidence directory.
Initial runs caught obsolete test fixtures that built the current schema then
only reset the version, and an old browser expectation about the focused chip.
Fixtures now drop newer tables before simulating the older version, and the
editor focuses a chip on open. One failed test run with two nested lifespans
for the same in-process FastAPI app was interrupted; the successful rerun
uses two cookie jars over one app lifespan.

SSH collector, probe scripts, transport and trust rules were unchanged.
The prior AN-310 synthetic measurements are historical, not rerun here.
Reused Linux SSH kept one authenticated session across three samples, while
one-shot SSH used three. The synthetic push receipt benchmark measured a
transport floor only. Node agents are not implemented. Tailnet deployment,
a denied real client, enabled SSH exports, and real Feishu permission and
delivery remain untested. Server ingress used an in-process proxy fixture.
Five visible navigation targets require the M2/M3 pages and are checked
in the final candidate. Independent code review and integration remain open.

Final five-item navigation and candidate regressions are recorded in
`../freeform-allocation-canvas/verification.md`. Exact M1 checkpoint:
`4c31296d9e34e4e736b09d97671baa5852cea3b7`.
