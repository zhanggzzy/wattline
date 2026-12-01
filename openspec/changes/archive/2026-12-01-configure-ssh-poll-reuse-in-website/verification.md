# AN-261 implementation verification

The dedicated checkout started at `ce0613e6acf3613dc214598d9081497512588fa5`. Both `git rev-parse HEAD origin/main` and `git ls-remote --exit-code origin refs/heads/main` returned that baseline. The AN-261 handoff records the implementation commit and includes the complete patch for `git am`.

## Repository and browser checks

From the repository root with Python 3.11 and the repository's Node/npm toolchain:

~~~sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -e '.[test,browser-test]'
.venv/bin/python -m playwright install chromium
.venv/bin/python -m pytest -q tests/test_global_configuration.py tests/test_ssh_polling.py tests/test_groups.py
.venv/bin/python -m pytest -q
.venv/bin/python -m py_compile wattline/app.py wattline/collector.py wattline/config.py wattline/history.py wattline/history_schema.py wattline/service.py wattline/transport.py openspec/changes/archive/2026-12-01-configure-ssh-poll-reuse-in-website/verify-ssh-configuration.py
node --check wattline/static/monitor.js
node --check wattline/static/groups.js
node --check wattline/static/locales.js
node tools/test_i18n.cjs
.venv/bin/python tools/browser_smoke.py
.venv/bin/python tools/resource_browser_smoke.py
OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate configure-ssh-poll-reuse-in-website --strict
git diff --check
git diff --cached --check
~~~

The run used the locally installed Playwright Chromium 159.0.8154.6. The command above installs it when needed. The focused pytest run reported `12 passed, 1 warning`. The full run reported `101 passed, 1 warning in 2.53s`. Both reported the existing Starlette TestClient deprecation warning. The v12 fixture preserved a persisted idle-memory override through migration to v13. It exercised JSON omission, explicit JSON true and false, both website values, the legacy idle-only request and exact response, persistence and clearing across fresh API lifespans. Concurrent versioned requests produced one success and one HTTP 409. A forced SQLite error returned HTTP 503 and rolled back the two-field transaction.

The browser and i18n commands exited 0. The existing browser suite reported `"result": "PASS"` with no page errors. The i18n command checked 496 dictionary keys. The resource browser suite reported the following additional result:

~~~text
PASS: localized SSH polling configuration, cancel, save, reload, stale edit, failed save, service restart, and restoration of JSON inheritance
~~~

The browser used the in-process API and temporary SQLite. The Chinese 390 px dialog and English desktop dialog both showed the saved state and its source. The browser exercised the built-in default, both explicit website values, file precedence after clearing, and preserving idle-memory settings. The generated dialog captures are `artifacts/an261-ssh-configuration-zh.png` and `artifacts/an261-ssh-configuration-en.png`.

The Python and JavaScript syntax checks and both Git whitespace checks exited 0 with no output. OpenSpec 1.14.2 reported `Change 'configure-ssh-poll-reuse-in-website' is valid`.

## Isolated OpenSSH

Use the throwaway AN-258 fixture image. The run reused its local linux/arm64 image `sha256:2fb5c217c298f41b4eb06700e0f558de8160841463f8cd5a140cde0b9df26a66`. Build it with the first command if the image is unavailable. The containers use loopback only, mount the current source read-only and generate disposable keys, configurations and probe data. The commands above and below use the archived fixture path. The original runs used the active change directory.

~~~sh
prior_change=openspec/changes/archive/2026-12-01-reuse-linux-poll-ssh
docker build --tag wattline-an258-ssh --file "$prior_change/ssh-fixture.Dockerfile" .
docker run --rm --network none --mount "type=bind,source=$PWD,target=/wattline,readonly" \
  -e PYTHONPATH=/wattline wattline-an258-ssh \
  python openspec/changes/archive/2026-12-01-configure-ssh-poll-reuse-in-website/verify-ssh-configuration.py
docker run --rm --network none --mount "type=bind,source=$PWD,target=/wattline,readonly" \
  -e PYTHONPATH=/wattline wattline-an258-ssh \
  python "$prior_change/verify-ssh-polling.py" --interval 2
~~~

The change fixture exited 0 with the following output:

~~~text
OpenSSH_9.2p1 Debian-2+deb12u10, OpenSSL 3.0.22 25 Aug 2026
JSON true: 3 full samples, ports=[52564, 52564, 52564], logins=1
failed write kept the master; website false drained a live probe and then closed it; 3 full samples, ports=[41712, 41716, 36792], logins=3
website true over JSON false after restart: 3 full samples, ports=[36812, 36812, 36812], logins=1
inherit JSON false: master closed, 3 full samples, ports=[36824, 44632, 44636], logins=3
~~~

The fixture calls the service mutation used by the HTTP route and exercises the normal sampler. It checks CPU, memory, system and boot evidence, confirms the CPU baseline survives the policy change, and confirms each retired master disconnects on the server. It holds a remote probe open to check that a disable waits for the in-flight sample. The archived regression fixture also exited 0. It observed one login for three default-config samples and three logins with JSON opt-out. It verified recovery after timeout, rejection of an untrusted replacement key, and cleanup on node disable, node removal and service shutdown.

## Coverage limits

Live sampling used Linux OpenSSH over container loopback with the two-second test cadence. Pinned Linux, Windows and local paths are covered by regression tests. Live Windows, GPU hardware, other browsers, real monitoring nodes and deployment are outside this verification.

## Independent review

Reviewer-DeepSeek (DeepSeek 4.1 Flash) passed AN-260 without required changes. The reviewer replayed the patch in an independent checkout and verified tree `c4134e336483af831bd512d1245590dcea2d1e0d`. The reviewer reran all 101 pytest tests, both Chromium checks, localization and syntax checks, OpenSpec strict validation, and the new and prior isolated OpenSSH fixtures. Independent checks also covered v11 and v12 database upgrades, a fresh database, the legacy idle-only API, a stale edit, a failed transaction, and the existing layered configuration.

## Main integration

Mika fast-forwarded the reviewed `edaa58120d08bbcd35d8c739bfd2af25c1d4e07f` commit onto remote main on 2026-12-01. The remote SHA matched exactly. Local verification reran all 101 tests, both Chromium checks, localization and syntax checks, and the isolated OpenSSH configuration fixture. It confirmed one login for three samples with reuse enabled and three logins with reuse disabled. The fixture also confirmed that a failed write keeps the active master and clearing the website override restores the explicit JSON value. OpenSpec strict passed for the active change and all 12 main specs after syncing machine-registry.
