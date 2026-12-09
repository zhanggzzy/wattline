# AN-373 implementation verification

Stage 1 self-test on 2026-12-09. This is not independent review or deployment validation.

## Git and OpenSpec

- Initial checkout was the project repository on local `main`, with `HEAD` and the queried `origin/main` both at `5a590ca60bce9d64a6079decf5c9acc58e381c73`. The existing working-tree Agent Runtime block in `AGENTS.md` is out of scope and excluded from the index and candidate.
- The implementation candidate is the local commit introducing this file. Obtain its exact SHA and diff with the commands below. AN-373's handoff separately gives the candidate SHA. No PR, push, spec sync, or archive is part of this stage.
- OpenSpec 1.14.2 offline resolved the repository root and `spec-driven`. The CLI found no prior active change. Proposal, design, `server-access` delta and tasks were prepared before source changes. Review and main integration tasks remain unchecked.

~~~sh
candidate=$(git log --diff-filter=A -1 --format=%H -- openspec/changes/enable-direct-http-access/verification.md)
git show -s --format=%H "$candidate"
git diff --stat 5a590ca60bce9d64a6079decf5c9acc58e381c73 "$candidate"
git diff 5a590ca60bce9d64a6079decf5c9acc58e381c73 "$candidate"
~~~

## Test commands and observed results

Run from the repository root with the project's Python 3.11+ `.venv` and browser-test dependencies.

| Command | Exit | Observed result |
| --- | --- | --- |
| `.venv/bin/python -m pip check` | 0 | No broken requirements found. |
| `.venv/bin/python -m pytest -q` | 0 | 182 passed, one Starlette TestClient deprecation warning. Includes direct IP request policy, Basic, private ingress, browser-scoped workspaces and volume-independent probe selection. |
| `node --check wattline/static/monitor.js` | 0 | Syntax accepted. |
| `node tools/test_i18n.cjs` | 0 | PASS, 616 message keys and locale/interpolation/storage checks. |
| `.venv/bin/python tools/browser_smoke.py` | 0 | Main browser suite returned PASS with no page errors. Archive view tested damaged-fixture retry, date/range behavior and sequential analysis of three machines, including no-history. |
| `.venv/bin/python tools/resource_browser_smoke.py` | 0 | Resource and layered configuration checks returned PASS. |
| `.venv/bin/python tools/planning_browser_smoke.py` | 0 | Canvas and timetable checks returned PASS. |
| `.venv/bin/python openspec/changes/enable-direct-http-access/verify-browser.py` | 0 | Real Chromium on a non-loopback HTTP origin reported a non-secure context, loaded the workbench, saved and read one synthetic person, and used the host-only HttpOnly cookie to isolate two sessions and their archive results. |
| `WATTLINE_INSTALL_FEISHU=0 .venv/bin/python openspec/changes/enable-direct-http-access/verify-compose.py --context colima` | 0 | Real candidate image healthy in all four modes. All assigned fixture containers, volumes and image tag were removed. |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate enable-direct-http-access --strict` | 0 | `Change 'enable-direct-http-access' is valid`. |
| `git diff --check` and `git diff --cached --check` | 0, 0 | No whitespace errors on the working and staged diffs. |

The first archive test and full browser pass exposed the previous private-mode quota's impact on browsing a third machine in plain HTTP. The tests failed before HTTP-specific idle reclamation and passed after it was implemented. HTTPS retains its existing behavior. The browser suite deliberately logs one gzip EOF from the corrupt fixture before verifying retry.

## Compose TCP results

Local Docker Engine 29.5.2 on Linux/arm64 (Ubuntu 24.04.4 LTS), with Compose 5.7.1. The script keeps the shipped host network, UID/GID and probe, overrides only test volumes/image identity, and uses a temporary high port. It checks `host 0 10001:10001 healthy` (host network, no published port mappings, configured user, and health status) before directly executing the packaged probe in each mode.

| Mode | TCP and persisted results |
| --- | --- |
| Omitted bind | Homepage and asset 200 via non-loopback IPv4. Wrong Host 400 and cross-origin write 403 even with forwarding headers. Same-origin synthetic write 201, read back as the only saved person. Loopback also answered. |
| Explicit non-loopback IP + Basic | Loopback connection refused. Non-loopback request without credentials or with bad credentials 401 with a Basic challenge. Valid credentials 200 and the same synthetic person remained visible. |
| Explicit IPv4 loopback | Non-loopback connection refused. Loopback homepage 200 and synthetic data retained. |
| Private HTTPS backend | Non-loopback connection refused. Unadorned loopback request 400, missing HTTPS marker 403, Funnel marker 403. Correct proxy headers returned 200. A write without its exact HTTPS Origin received 403, and a correctly marked same-origin synthetic write received 201 and persisted. |

## Verification boundaries

- Writable mounts, SQLite data, password, disabled node and archive samples used by the fixtures are disposable synthetic data. No real node, SSH collection, user configuration, existing service, firewall, proxy or Tailnet was accessed or changed.
- Host networking was tested at the Linux Engine inside local Colima, not external LAN or Tailnet routing, Docker Desktop or a deployed instance. HTTPS backend checks used simulated same-host proxy headers over loopback. No actual TLS session, Serve/Funnel endpoint or certificates were used. Chromium was the real browser tested. IPv6 authority/bind/probe logic has unit coverage, not an IPv6 VM ingress test.
- Without `server`, reachable clients gain access under the new all-IPv4 default. Retaining the previous ordinary loopback boundary requires explicitly adding `"bind_host": "127.0.0.1"` before restart. No persistent data format changes. Plain HTTP does not encrypt archive cookies or Basic credentials in transit.
