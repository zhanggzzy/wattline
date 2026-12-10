# AN-380 main integration verification

Parents: remote main `1db6f2f399bd88f0d3830e35a8c8a7ed76d4f7f7` and reviewed release candidate `204ad50eb26889f63c63f4d3cb28493ab8da185d`. Local integration preserves both Monitor initializers and adapts the SSH history/count action to the existing standalone People route. The SSH browser fixture verifies that the standalone People page shows the count and opens the SSH dialog, in addition to the existing directory modal and RSA registration flow.

Actual local results on the merged worktree on 2026-12-10:

- Python 3.11 `python -m pip install -e '.[test,browser-test,feishu]'` and `python -m pytest -q`: exit 0, 227 passed, one existing Starlette/httpx deprecation warning.
- Chromium 158.0.8127.108: `python tools/<fixture>.py --browser <local Chromium>` for `ssh_grants_browser_smoke`, `resource_browser_smoke`, `planning_browser_smoke`, `browser_smoke`: exit 0 for all four. The last emits its expected synthetic EOF/retry diagnostic, JSON result PASS and no page errors.
- `docker run --rm --network none --user 0:0 --entrypoint python --env PYTHONPATH=/candidate --env PYTHONDONTWRITEBYTECODE=1 --mount "type=bind,src=$PWD,dst=/candidate,readonly" wattline-an386-test-ssh:local /candidate/tests/fixtures/person_grant_openssh.py`: exit 0, both PASS lines, including RSA/SHA-2, Ed25519 and ECDSA login. Fixture image ID `sha256:bd97c45d51ca201fff0d76a07d09aab0cd65b1af5687626aabfe8b88ad82cc99`.
- `node --check` for each static JS and `node tools/test_i18n.cjs`: exit 0, 709 locale keys verified.
- OpenSpec `1.14.2 validate integrate-person-ssh-workbench --strict` and `validate --specs --strict`: exit 0, 22 main specs passed. No normative delta. `git diff --check` and staged whitespace check passed.

These are the coordinator's local integration tests, not an independent integration review. No production hosts or credentials, no deployment or rollback rehearsal, and no non-Chromium matrix.

## AN-392 source-observation rework (2026-12-10)

- Imported and fast-forwarded to the exact AN-389 merge candidate `17c98f8177bfa89c2c7ba69a84d213a2826b8ecb` after checking its bundle, tree and both parents. Incoming bundle SHA-256 `4b4d54ba27882666c403ba8258e7e213730d2a40ee17dbd6e3bd8de1370fe5a6`.
- The probe saw the inherited 512 MiB tolerance while the registered Machine retained its 256 MiB default. The candidate previously returned an observation in the snapshot without publishing it to the live roster. A separate early return skipped changed boot evidence when projection membership and eligibility were identical.
- `wattline/service.py` separates the probe copy from the registered instance. `wattline/ssh_grant_service.py` verifies the original instance before any observation update and persists changed observations even on an unchanged projection. The live sampler may still display an in-flight result with its starting policy after a non-restarting settings update, but does not write that superseded tick or use it as authorization evidence. Removed or re-registered sources do not get old display samples or persisted observations.
- The v16 migration test uses two successful historical ticks with the same boot and no row in `machine_observations`. Only the tick with explicit `scope: host` seeds positive host evidence and grant eligibility. Remote main had a default-to-host seed for missing scope. This rework deliberately retains the reviewed candidate's stricter filter, so the missing-scope source remains separate and ineligible until a verified live observation. Already persisted observations retain the candidate's existing handling. No history migration or display fallback was added.

### Reproduction and verification

Run from the repository root with Python 3.11+, Node and Chromium. The fixtures use only synthetic inputs and temporary directories.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -e '.[test,browser-test,feishu]'
.venv/bin/python -m pytest -q tests/test_ssh_grants.py \
  -k 'idle_override or superseded_registration or legacy_tick_without_scope'
.venv/bin/python -m pytest -q tests/test_ssh_grants.py tests/test_machine_views.py \
  tests/test_monitor.py::test_layered_tolerance_uses_membership_at_start_of_each_sample \
  tests/test_workbench_details.py
.venv/bin/python -m pytest -q
```

The narrow selection with the same test file on `17c98f8` exited 1 with 6 failed and 1 passed. All three override variants could not publish the first observation. The three late-result variants exposed stale publication or history. The unchanged legacy boundary passed. On the fixed tree the same selection exited 0 with 7 passed, the broader focused command exited 0 with 57 passed, and full pytest exited 0 with 234 passed and one pre-existing Starlette/httpx deprecation warning. The first full run during rework caught a fixture that reused an outdated Machine after configuring it and the required in-flight metrics display behavior. Both were addressed and rerun without weakening the assertions.

The isolated Linux OpenSSH command below exited 0 with both fixture checks passing, including restricted writes, lost receipts after writes, and real RSA/SHA-2, ECDSA and Ed25519 login without changing the sshd policy. The image ID is `sha256:bd97c45d51ca201fff0d76a07d09aab0cd65b1af5687626aabfe8b88ad82cc99`.

```sh
docker run --rm --pull never --network none --user 0:0 --entrypoint python \
  --env PYTHONPATH=/candidate --env PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,src=$PWD,dst=/candidate,readonly" \
  wattline-an386-test-ssh:local /candidate/tests/fixtures/person_grant_openssh.py
```

With `CHROMIUM` pointing to a local Chromium binary, all four synthetic browser checks exited 0 on Chrome 158.0.8127.108. They cover the standalone People entry and grant dialog, workbench throughput, resources, configuration, canvas and planning. `browser_smoke` emitted its expected archive EOF/retry diagnostic and returned `PASS` with no page errors.

```sh
for tool in ssh_grants_browser_smoke resource_browser_smoke planning_browser_smoke browser_smoke; do
  .venv/bin/python "tools/$tool.py" --browser "$CHROMIUM" || exit
done
for js in wattline/static/*.js; do node --check "$js" || exit; done
node tools/test_i18n.cjs
OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate integrate-person-ssh-workbench --strict
OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate --specs --strict
git diff --check
git diff --cached --check
```

Static JS syntax and i18n exited 0 (709 keys). OpenSpec 1.14.2 strict accepted the change with `skip_specs: true` and all 22 main specs. Both whitespace checks exited 0.

These results are implementer self-tests. Independent review remains unchecked. No real nodes or credentials, no push, deployment or rollback rehearsal, and no Firefox/WebKit or OpenSSH version matrix.
