# AN-408 implementation verification

- Baseline: `b15b1847f49366c35b6503c3698fed2a7b909cd0`. The Multica checkout of `main` and local `origin/main` both resolved to that commit at the start of the task. `git merge-base --is-ancestor b15b184 HEAD` exited 0.
- Scope: local candidate only. The attached handoff report records the candidate and bundle hashes. Independent review is AN-407 and was not performed by the implementer.
- Environment: task-local Python 3.11.17 virtualenv, Node 26.11.0, OpenSpec 1.14.2, Chrome 158.0.8127.108, macOS arm64. The pre-existing disposable test image was `wattline-an386-test-ssh:local`, image ID `sha256:bd97c45d51ca201fff0d76a07d09aab0cd65b1af5687626aabfe8b88ad82cc99`, with Python 3.12.16 and Debian OpenSSH 9.2p1.

## Reproduce

```sh
/opt/homebrew/bin/python3.11 -m venv .venv
.venv/bin/python -m pip install -e '.[test,browser-test,feishu]'
.venv/bin/python -m pytest -q -rs -o faulthandler_timeout=25
.venv/bin/python -m pytest -q -o faulthandler_timeout=18 tests/test_ssh_grants.py tests/test_ssh_polling.py tests/test_managed_ssh.py
docker run --rm --network none --user 0:0 --entrypoint python \
  --env PYTHONPATH=/candidate --env PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,src=$PWD,dst=/candidate,readonly" \
  wattline-an386-test-ssh:local /candidate/tests/fixtures/person_grant_openssh.py
node tools/test_i18n.cjs
for f in wattline/static/*.js; do node --check "$f" || exit; done
chrome='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
.venv/bin/python tools/ssh_grants_browser_smoke.py --browser "$chrome"
.venv/bin/python tools/browser_smoke.py --browser "$chrome"
.venv/bin/python tools/resource_browser_smoke.py --browser "$chrome"
.venv/bin/python tools/planning_browser_smoke.py --browser "$chrome"
OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate unify-wattline-ssh-authorization --strict
git diff --check
git diff --cached --check
```

The operations guide describes building a compatible disposable OpenSSH image if the local tag is unavailable.

## Results

- Full suite, exit 0: `239 passed, 1 warning in 10.79s`. Focused SSH suite, exit 0: `71 passed, 1 warning in 3.79s`. The warning was the existing Starlette TestClient/httpx deprecation. The earlier run without the optional SDK skipped two offline tests. Both ran successfully after installing the `feishu` extra.
- Real OpenSSH, exit 0: legacy collection-only and dual-key layouts preserved polling and denied the new read-only endpoint check. After fixture-only manual migration, one platform public-key line performed pinned identification, one-shot collection and reusable-session collection, and the same key verified the endpoint, sent explicitly confirmed person grants and read back both history views. The previous grant key could no longer log in. Plain shell and remote forwarding were denied for the platform key. A duplicate platform line was refused at verification and not altered.
- The same isolated OpenSSH run covered pinned access at a non-default port, wrong host key, password/agent isolation, key-path rejection, byte-exact preservation of unrelated manual entries, hybrid manual and platform authority, malformed source refusal, read-only absence, a lost write receipt, and successful personnel login with RSA/SHA-2, Ed25519 and ECDSA. RSA/SHA-1 remained disabled.
- Startup tests upgrade a synthetic v17 database with an old preview, queued job and sending job. Old previews disappear, queued writes are cancelled without sending, sending state remains possible residue, and the pin requires re-verification. Old settings are ignored without opening the separate identity. Ordinary assignment and allocation-canvas saves cause neither an SSH dispatch nor a ledger entry.
- The four browser smoke commands exited 0 on synthetic data. The grant smoke exercised no target switch, bilingual key and pin dialogs, exact preview/cancel/confirm, mock worker read-back, manual reconciliation, 320px and 1440px layout and forced colors. The overview browser logs an intentional archive EOF for its error/retry scenario and ends with `result: PASS` and no page errors. The resource and planning smokes pass. No CSS, dialog shell or navigation styling was added.
- i18n: `PASS: 712 message keys` with parity and reference checks. All static JavaScript passed `node --check`. Strict: `Change 'unify-wattline-ssh-authorization' is valid`. Diff whitespace and index checks passed. The exact baseline collector command was also checked against the new dispatcher by piping `git show b15b184:wattline/host_probe.py` into `probe_request`.

## Limits

No real endpoints, credentials, network ACLs, deployed Tailnet/Basic instances, Windows SSH servers or GPU hardware were used. Access modes were checked through synthetic API clients. Browser regression ran on Chrome only. The disposable OpenSSH fixture runs against the read-only candidate mount; it does not validate an actual server rollout, account policy or key audit. The operator must verify the effective SSH config and manually remove obsolete entries. The shared key can use both remote capabilities where the combined entry is installed. Not pushed, merged, deployed, synced or archived.
