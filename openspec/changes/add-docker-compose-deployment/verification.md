# AN-352 implementation verification

2026-12-09 (Asia/Shanghai), Executor-Codex. This is implementation self-verification, not the independent review. `git ls-remote --exit-code origin refs/heads/main` returned `139938f35bc0a0d348f309381e80e6cf979ae6b4`, equal to the initial local `HEAD`. The only initial worktree change was the local AGENTS runtime block. It was left intact and excluded from the index. The candidate is the local commit containing this record. Its exact SHA is supplied in AN-352 rather than embedded in its own tree. Inspect it with `git show --stat <candidate-sha>` and `git diff 139938f35bc0a0d348f309381e80e6cf979ae6b4 <candidate-sha>`. No push or deployment was performed.

## Compose (tasks 1.1, 1.2, 2.1)

The local context was `colima` (Engine `29.5.2`, `linux/arm64`). The macOS CLI had Compose `5.7.1` and the Colima guest had Compose `v5.1.4`. The image build resolved `python:3.12-slim-bookworm` to `sha256:935c3c5b12357a7e10caa9c1e6ca5692344d97cf229832ef584be2cec9fc03df`. Socket and mount checks ran inside the Linux guest, on a disposable project and free port, with no production configuration, data, nodes or credentials.

| Command or check | Actual result |
| --- | --- |
| `docker --context colima compose -p wattline-an352-check -f compose.yaml config -q` and the same with `-f compose.ssh.yaml` | Both exit 0. Rendered config has `network_mode: host`, no `ports`, all capabilities dropped, no-new-privileges, read-only config and optional SSH directories, writable data directory. |
| `docker --context colima compose --progress plain -p wattline-an352-3446c186 -f compose.yaml build wattline` | Exit 0. Built the Python 3.12 Bookworm image with `wattline==0.1.0` and OpenSSH. The initial iteration with a separate Dockerfile frontend directive waited on Docker Hub and was canceled (130). The delivered Dockerfile does not need that extra frontend. |
| `WATTLINE_INSTALL_FEISHU=1 docker --context colima compose --progress plain -p wattline-an352-3446c186-feishu -f compose.yaml build wattline`, then `docker --context colima run --rm --network none wattline-an352-3446c186-feishu-wattline python -c 'import lark_oapi; print("Feishu SDK import OK")'` | Both exit 0. `lark-oapi==1.9.0` installed and `Feishu SDK import OK` printed with networking disabled. The temporary image tag was removed. |
| `colima ssh -- sh -c 'cd "$1" && sh openspec/changes/add-docker-compose-deployment/verify-compose.sh' sh "$PWD"` | Exit 0 (`wattline-verify-pcvphhan`). Validated actual BuildKit exclusions with fake config, secret and database files, the image/blank instance, packaged static assets, UID 10001, `OpenSSH_9.2p1`, and read-only config and SSH mounts. An earlier smoke run exited 1 because the synthetic allowlist test had omitted the intentionally enabled `Dockerfile` from its expected output. It was corrected before the successful run. |
| Linux socket and HTTP assertions in the same smoke run | Uvicorn logged `http://127.0.0.1:40881`, the container was healthy, Docker inspect reported `host false 0` (network, privileged, port bindings), `ss` showed only `127.0.0.1:40881`, loopback HTTP succeeded and HTTP to guest non-loopback IPv4 addresses failed. Simulated same-host proxy requests checked wrong Host (400), missing HTTPS marker (403), Funnel (403), correct GET (200), cross-origin POST (403), and same-origin POST (201). |
| Persistence and restore in the same smoke run | Created a person via the API and published a synthetic indexed gzip archive while the instance was stopped. Verified SQLite WAL mode, saved person and readable archive after a changed container ID. Saved the image and stopped-state config/data tar, wrote additional state, restored the backup, started the saved image, and confirmed the later write was absent and the original archive readable. The same image revision was used for the restore rehearsal. |
| Cleanup in the same smoke run | `docker compose down` removed the project container. The script checked no containers remained with its label and removed temporary image tags and bind directories. No global cache prune. |

The smoke script can be run on a Linux Docker host from the checkout with
`sh openspec/changes/add-docker-compose-deployment/verify-compose.sh`. It uses
temporary absolute bind paths so it need not touch the default `wattline-local`
paths. Use an Engine that is local to the shell running it.

## Repository checks (task 2.1)

| Command | Actual result |
| --- | --- |
| `.venv/bin/python -m pip check` | Exit 0, `No broken requirements found.` |
| `.venv/bin/python -m pytest -q` | Exit 0, `140 passed, 1 warning in 7.36s`. The warning was the Starlette `httpx` TestClient deprecation. |
| `node --check wattline/static/monitor.js`, `sh -n openspec/changes/add-docker-compose-deployment/verify-compose.sh`, `.venv/bin/python -m py_compile docker/healthcheck.py` | Exit 0 each. No front-end behavior changed, so the browser fixture scripts were not required. |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate add-docker-compose-deployment --strict` | Exit 0, `Change 'add-docker-compose-deployment' is valid`. |
| `git diff --check`, `git diff --cached --check` | Exit 0 each. The staged-path list and `git show :AGENTS.md` were checked separately for the local-only runtime block. |

## Scope and handoff (task 2.2)

The candidate adds `.dockerignore`, `Dockerfile`, `compose.yaml`, `compose.ssh.yaml`, the health probe, the empty JSON, and a local ignore rule. `README.md` and the private team guide cover first start, inspection, stopping, optional SSH and Serve, and upgrade/rollback. It does not change the launcher, runtime access checks, schema, or product features.

Not exercised: native Linux amd64, Docker Desktop or macOS host ingress, real Tailnet policy or reverse proxy configuration, authenticated SSH or real collection, local Basic authentication in the container, an actual cross-version upgrade, or import of an existing self-managed deployment. No real Feishu connection was made. The change stays active with AN-351 independent review unchecked.
