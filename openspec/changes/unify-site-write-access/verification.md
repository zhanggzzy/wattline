## AN-419 executor verification

Baseline `7ea69f29d311940d88a8d875a96e19e4deae362b` was both checkout HEAD and fetched `origin/main`. Candidate is the commit containing this note. The change remains active for AN-418 independent review. No instance, live target, deploy configuration, or shared branch was changed.

### Before and after

With synthetic plain HTTP host and non-loopback ASGI peer at the baseline, `GET /api/snapshot` returned 200 without the grant controls, person-key POST and target PUT returned 403 `untrusted_management`, and both assignment saves returned 200 with empty jobs and the same denial. Candidate Chromium used a real TCP socket on an ephemeral local private IPv4, with no credential, HTTPS, proxy, or browser request interception for this journey. The fixture admitted only the same machine's non-loopback socket peer and disabled proxy headers. The browser sent matching Origin and JSON. Key POST returned 201, target PUT, machine-assignment PUT, and canvas-batch POST returned 200. Both saves reached written status using mocked SSH in this browser test. The isolated OpenSSH run independently proved actual write and read-back through both save paths, successful person-key login, preserved manual entries, no duplicate work, and no removal of keys on release.

### Executed checks

| Command | Result |
| --- | --- |
| `.venv/bin/python -m pytest -q tests/test_ssh_grants.py` | Exit 0, 46 passed. Direct HTTP continues to reject wrong Host, Origin, Fetch Metadata and content type with no mutation; configured Basic and private proxy checks still reject unauthorized writes, including forged forwarding fields. |
| `.venv/bin/python -m pytest -q -rs` | macOS 3.12.16 with `lark-oapi` 1.9.0. Exit 1, 240 passed both on candidate and on a pristine baseline archive. Same timeout in `test_settings_replace_sampler_without_overlap_and_disabled_hosts_stay_idle`. No scheduler changes or test exclusion. |
| `.venv/bin/python tools/browser_smoke.py`, `.venv/bin/python tools/resource_browser_smoke.py`, `.venv/bin/python tools/planning_browser_smoke.py` | 3 exits 0. Chromium 160.0.8195.19, Playwright 1.66.0. |
| `.venv/bin/python tools/ssh_grants_browser_smoke.py --http-address "$(ipconfig getifaddr en0)" --screenshots ../an419-evidence/browser` | Exit 0. Native browser network and mocked SSH journey above, plus managed SSH and timeline regressions using synthetic in-process HTTP. |
| `for f in wattline/static/*.js; do node --check "$f"; done` and `node tools/test_i18n.cjs` | Exit 0, all static JS syntax and 745 bilingual message keys. Existing CSS layers, tokens, typography, panels, dialogs, states, icons and confirmation behavior kept. Browser suites exercised 320–1440 px, selected forced-colors and 200% scenarios, and keyboard focus. |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate unify-site-write-access --strict` and `validate --specs --strict` with the same launcher | Exit 0, change valid, 22 main specs passed. The change delta supersedes the retired requirement after review and sync. |
| `git diff --check` and `git diff --cached --check` | Exit 0. |

Actual isolated OpenSSH 9.2 fixture (exit 0, six PASS lines):

```sh
docker run --rm --network none --user 0:0 --entrypoint python \
  --env PYTHONPATH=/candidate --env PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,src=$PWD,dst=/candidate,readonly" \
  wattline-an386-test-ssh:local /candidate/tests/fixtures/person_grant_openssh.py
```

Fixture image ID `sha256:bd97c45d51ca201fff0d76a07d09aab0cd65b1af5687626aabfe8b88ad82cc99`. The HTTP peer in OpenSSH tests was modeled in ASGI, and only the isolated target SSH was on real sockets. Verified the host pin, one platform key, fixed account and command, real signed login, actual canvas and machine-detail deliveries, read-back, deduplication, non-revoking releases, unchanged external lines, ambiguous or uncertain failure handling, and no new SSH policy.

An extra comparison used `wattline-an419-tests:local`, derived from the fixture image with pytest 8.4.2 and pytest-asyncio 1.5.0. On clean bind-mounted trees with `--network none`, `python -m pytest -q -rs -p no:cacheprovider` exited 1 for both. Candidate 236 passed, 3 failed, 2 optional Feishu tests skipped. Baseline 235 passed, 4 failed, 2 skipped. Both had the sampler timeout and missing network counters in the loopback-only container. The candidate's other scheduler timeout passed when rerun in isolation on both trees. The bare baseline container also exposed stale image package metadata and a TestClient cross-event-loop error. This supplemental run is not a green release gate.

No Firefox, WebKit, real reverse proxy, deployed instance or production machine was exercised. This is executor evidence, not independent review.
