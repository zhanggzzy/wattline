# AN-370 review and integration

## Independent review — 2026-12-09

AN-372, Reviewer-DeepSeek (configured model `deepseek/deepseek-flash`), reported a pass against candidate `84398e451fd564cbf9c5459ee7b5f96711ed0826`, based on `5a590ca60bce9d64a6079decf5c9acc58e381c73`. The reviewer's report is the top-level handoff in AN-372 (comment `01a25a2d-f0ec-74f2-893a-5b14334cf949`). The reviewer did not edit the implementation. The candidate commit records the actual diff. No PR was used.

Independent reruns reported 182 pytest passes, valid OpenSpec strict, clean working and staged diff checks, JavaScript syntax and i18n passes, live uvicorn IP/loopback/Basic/private-mode checks, Chromium workspace isolation and archive smoke, and four healthy synthetic Colima Compose modes using the packaged probe. The reviewer also exercised explicit IPv6 loopback. This did not validate a live IPv6 wildcard entry, actual Tailnet, an HTTPS terminator, or the user's deployment. [Stage 1 verification](verification.md) has the reproduction commands and synthetic fixture boundaries.

Ordinary mode upgrades that omit `bind_host` expand listening to all IPv4 interfaces. Use `127.0.0.1` explicitly to retain loopback, and remove the setting before rolling back to a build that does not recognize it. Direct HTTP accepts a literal IP or `localhost`, not a DNS hostname. Unauthenticated clients that can reach the port can write and can consume the bounded archive workspace pool. No persistent data format change or instance operation was part of this delivery.

## Main integration — 2026-12-09

Mika verified the fixed checkout and the reviewed diff. These are integration checks, separate from independent review.

| Command | Exit | Observed result |
| --- | --- | --- |
| `.venv/bin/python -m pytest -q` | 0 | 182 passed, one Starlette TestClient deprecation warning. |
| `node --check wattline/static/monitor.js` | 0 | Syntax accepted. |
| `.venv/bin/python tools/browser_smoke.py`, `.venv/bin/python tools/resource_browser_smoke.py`, `.venv/bin/python tools/planning_browser_smoke.py` | 0 each | Chromium smoke checks passed, including retry after the intentionally corrupt archive fixture. |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate enable-direct-http-access --strict` | 0 | Candidate change valid. |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate --specs` | 0 | 18 passed, 0 failed after syncing `server-access` (3 added and 2 modified requirements). |
| `git diff --check`, `git diff --cached --check`, `git diff 5a590ca..84398e4 --check` | 0 each | No whitespace errors. |
| `git push origin 84398e451fd564cbf9c5459ee7b5f96711ed0826:refs/heads/main` | 0 | Fast-forwarded remote main from `5a590ca` to `84398e4`. |
| `git ls-remote --exit-code origin refs/heads/main` | 0 | Confirmed `84398e451fd564cbf9c5459ee7b5f96711ed0826` as the remote main SHA for the implementation. |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 archive enable-direct-http-access --skip-specs --yes` | 0 | All 6 tasks complete. Archived to `2026-12-09-enable-direct-http-access`, retaining metadata. The flag avoided a second spec write after the verified sync. |

The archive closeout commit records the spec sync and this evidence without changing the reviewed application tree. Its own SHA and remote readback are recorded on AN-370 at delivery. In the historical stage 1 commands, the active change path is valid at the candidate commit. Run those commands there, or use the archived path for the two standalone verification scripts in subsequent checkouts.
