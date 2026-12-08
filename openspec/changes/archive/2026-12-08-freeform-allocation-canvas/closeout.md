# Wattline v4.1 integration closeout

AN-308, 2026-12-08. This closes engineering verification and OpenSpec
tracking. User acceptance and instance upgrades are separate.

- Published baseline: `1de6557c624cbd1a631d38d68f9f2df6d5ca1620`.
- AN-350 candidate: `42e8f467ccc9c7f0fe6b9718b07a787f102b0261`. The
  retained local pre-v4.1 backup is `8dd6e47`.
- AN-349 Reviewer-DeepSeek (DeepSeek Flash) explicitly passed this candidate:
  140 tests, three synthetic Chromium checks, 590 localization keys, strict
  OpenSpec validation, and synthetic migration/backup restoration. The
  reviewed implementation is unchanged in this closeout.
- Mika re-ran `.venv/bin/python -m pytest -q` (140 passed, one existing
  deprecation warning), the README's three Chromium checks, `node --check`
  for monitor/groups/schedule/allocation/locales, `node tools/test_i18n.cjs`,
  and the shared-operations and allocation migration/restore scripts (all
  exited 0). The M2 migration script targets M2 checkpoint `c750270`, not
  the v16 binary. Each change retains its candidate `verification.md`.
- Synced three changes into seven canonical capabilities. Long reviewed
  statements were split without changing their commitments. Strict
  validation before archive passed 20/20 (17 specs, three changes).
- Nonblocking review notes: guard the M2 checkpoint script, make allocation
  state failures visible in the canvas, clarify source-level room edits,
  and clarify source identifiers for Feishu webhook publication. No real
  Tailnet, SSH target, Feishu tenant, instance deployment, or non-Chromium
  browser was tested.
