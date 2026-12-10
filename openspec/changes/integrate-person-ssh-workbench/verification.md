# AN-380 main integration verification

Parents: remote main `1db6f2f399bd88f0d3830e35a8c8a7ed76d4f7f7` and reviewed release candidate `204ad50eb26889f63c63f4d3cb28493ab8da185d`. Local integration preserves both Monitor initializers and adapts the SSH history/count action to the existing standalone People route. The SSH browser fixture verifies that the standalone People page shows the count and opens the SSH dialog, in addition to the existing directory modal and RSA registration flow.

Actual local results on the merged worktree on 2026-12-10:

- Python 3.11 `python -m pip install -e '.[test,browser-test,feishu]'` and `python -m pytest -q`: exit 0, 227 passed, one existing Starlette/httpx deprecation warning.
- Chromium 158.0.8127.108: `python tools/<fixture>.py --browser <local Chromium>` for `ssh_grants_browser_smoke`, `resource_browser_smoke`, `planning_browser_smoke`, `browser_smoke`: exit 0 for all four. The last emits its expected synthetic EOF/retry diagnostic, JSON result PASS and no page errors.
- `docker run --rm --network none --user 0:0 --entrypoint python --env PYTHONPATH=/candidate --env PYTHONDONTWRITEBYTECODE=1 --mount "type=bind,src=$PWD,dst=/candidate,readonly" wattline-an386-test-ssh:local /candidate/tests/fixtures/person_grant_openssh.py`: exit 0, both PASS lines, including RSA/SHA-2, Ed25519 and ECDSA login. Fixture image ID `sha256:bd97c45d51ca201fff0d76a07d09aab0cd65b1af5687626aabfe8b88ad82cc99`.
- `node --check` for each static JS and `node tools/test_i18n.cjs`: exit 0, 709 locale keys verified.
- OpenSpec `1.14.2 validate integrate-person-ssh-workbench --strict` and `validate --specs --strict`: exit 0, 22 main specs passed. No normative delta. `git diff --check` and staged whitespace check passed.

These are the coordinator's local integration tests, not an independent integration review. No production hosts or credentials, no deployment or rollback rehearsal, and no non-Chromium matrix.
