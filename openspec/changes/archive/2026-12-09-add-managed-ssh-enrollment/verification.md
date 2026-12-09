# AN-367 implementation verification

## Candidate and scope

- Baseline `0337a8e8a22553f2d4b57de59f8620212e9c12bc` was the local HEAD, origin tracking revision and observed remote main at the start. The reviewed design source was AN-365 v1.1 with the SHA-256 recorded in [design.md](design.md).
- Inspect the local candidate via `git show refs/wattline-candidates/an-367` and `git diff 0337a8e8a22553f2d4b57de59f8620212e9c12bc refs/wattline-candidates/an-367`. The Multica handoff records the exact candidate commit SHA. No main commit, push, PR or deployment was made.
- Main implementation paths are `wattline/managed_ssh.py`, `ssh_askpass.py`, `collector.py`, `transport.py`, `service.py`, `config.py`, `app.py`, the registration and removal UI, `pyproject.toml`, and `README.md`. This is implementation self-verification, not independent review. Tasks 3.2 and 3.3 remain open.

## Commands and actual results

| Command from repo root | Exit | Observed result |
| --- | ---: | --- |
| `.venv/bin/python -m pip install --no-build-isolation --no-deps -e .` | 0 | Installed the updated package and askpass entry point into the Python 3.11.17 project environment. |
| `.venv/bin/python -m pytest -q` | 0 | 157 passed, including 17 managed SSH cases. One existing Starlette TestClient deprecation warning. |
| `node --check wattline/static/monitor.js` and `node --check wattline/static/locales.js` | 0 | No syntax errors. |
| `node tools/test_i18n.cjs` | 0 | 616 keys, parity and interpolation checks passed. |
| `.venv/bin/python -u tools/browser_smoke.py` | 0 | Chromium 159.0.8154.6, both locales, no page errors. Confirmed fingerprint gating, password clearance after request and dismissal, residual key and removal wording, and external/Windows form behavior. |
| `.venv/bin/python tools/resource_browser_smoke.py` | 0 | Resource and global SSH polling configuration checks passed using the in-process API. |
| `.venv/bin/python tools/planning_browser_smoke.py` | 0 | Canvas and usage schedule checks passed using the in-process API. |
| `docker --context colima compose -f compose.yaml config -q` and `docker --context colima compose -f compose.yaml -f compose.ssh.yaml config -q` | 0 | Base and read-only external SSH override parsed successfully. |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate add-managed-ssh-enrollment --strict` | 0 | Change valid. |
| `git diff --check` and `git diff --cached --check` | 0 | No whitespace errors. Also checked the candidate-only index and confirmed it did not contain the runtime-injected AGENTS.md content. |

The Python tests also cover missing or unsafe identity files, 64-token eviction and replay, pre-password rejection after host key changes, failure-stage classification, password exclusion from responses, subprocess arguments and environment, one-use socket cleanup, result gates, SQLite/trust write failure and rollback failure, and removal with no remote calls. The split between install and load verification follows the upstream OpenSSH helper behavior. [OpenSSH ssh-copy-id source](https://github.com/openssh/openssh-portable/blob/master/contrib/ssh-copy-id) and [OpenSSH askpass source](https://github.com/openssh/openssh-portable/blob/master/readpass.c).

## Real OpenSSH on a synthetic target

The container checks use Docker with Colima Linux arm64 and a Debian OpenSSH 9.2p1 client/server. No container publishes a port or joins a network with real targets. The fixture starts a disposable loopback SSH server with generated keys, a synthetic machine identity and purpose-built low-privilege accounts. The Wattline process runs as UID/GID 10001 without privileges over a read-only external SSH volume. The empty instance check runs the packaged binary with the Compose example, non-root UID, all capabilities dropped, no privilege escalation, a fresh persistent volume and no SSH override.

- `docker --context colima build --tag wattline-an367-candidate:local .` exited 0. The normal Dockerfile packaged the app and askpass entry point on the Debian 12 base.
- To test the final source after adding the explicit default-identity suppression, a local runtime layer was built with exit 0 using `docker --context colima build -f - --tag wattline-an367-runtime-final:local .`. Its two-line Dockerfile was `FROM wattline-an367-candidate:local` and `COPY wattline/ /usr/local/lib/python3.12/site-packages/wattline/`. Runtime layer digest `sha256:d85bb208e04db0f87345c34007e26945a6cd7f7e4499700bc2a8aa66c5579a80`.
- `DOCKER_CONTEXT=colima bash tests/fixtures/run_managed_ssh_container.sh wattline-an367-runtime-final:local wattline-an258-ssh:latest` exited 0. The cached second image supplied only the Debian SSH server tooling. The script also supports building the disposable SSH server layer without a cached SSH server image by omitting that argument.
- The real OpenSSH fixture passed wrong-password and remote-write rejection, rejection of a host key changed after preflight, single public key installation, key-only identification and collection, two poll frames over one session, reuse after a registry restart, rejection when only the separate mounted identity was admissible, local removal preserving target authorization and trust, and re-enrollment without a duplicate line. The packaged empty instance also started twice with the same data volume and key and no SSH mount.
- Diagnosis runs are not counted as passes. The first browser run needed legacy-path fixtures to select External explicitly. The initial real SSH harness needed a disposable machine-id, UID record and the packaged helper module rather than relying on inherited PYTHONPATH. A slow package-index fetch for an optional fresh SSH-server layer was stopped in favor of the cached Debian SSH tools.

## Not exercised

- No production targets, addresses, private configuration, credentials, existing deployments, or existing data were accessed. No Compose service was deployed. The container runtime checks use an isolated equivalent of the relevant app-side settings, not a live Compose upgrade.
- Native macOS SSH enrollment, Linux amd64/Docker Desktop, real Tailnet, Windows SSH servers, PAM keyboard-interactive prompts, browser password managers, SELinux and nonstandard or restricted target shells were not exercised. The external/Windows regressions use the existing synthetic suites.
- No crash-after-install recovery is provided. A target public key can remain if an installation completes but Wattline cannot register. Older binaries require the pre-upgrade backup once managed node records exist. No independent review, integration or remote main update is claimed.

## Independent review and integration (2026-12-09)

- AN-366 independently approved the exact AN-367 candidate `0c7b096871b4d83f4fd8d12a9fe50ce0c2a691a3` with no blocking findings. The review completed at 08:06 UTC and independently reproduced the 157 Python tests, the three Chromium smoke suites, Compose configuration and the isolated Debian OpenSSH 9.2p1 checks described above. It did not exercise a deployed Compose upgrade, actual Tailnet access, native macOS enrollment, PAM keyboard-interactive, or other environments listed above.
- Mika fast-forwarded local main to the reviewed candidate without replacing working files. On the exact candidate, `.venv/bin/python -m pytest -q` exited 0 (157 passed, one pre-existing warning), the two Node syntax checks and `node tools/test_i18n.cjs` exited 0 (616 keys), and strict change validation and `git diff --check` exited 0. The candidate index contains the repository copy of AGENTS.md without the runtime injection.
- `git push origin HEAD:refs/heads/main` fast-forwarded remote main from `0337a8e` to the reviewed implementation. `git ls-remote --exit-code --heads origin main` returned `0c7b096871b4d83f4fd8d12a9fe50ce0c2a691a3` after the push. This establishes repository integration, not deployment.
- The three delta specifications were merged into `machine-registry`, `managed-ssh-enrollment`, and `server-access`. Main spec validation exited 0 (18 passed). This documentation follow-up does not alter the reviewed implementation.
