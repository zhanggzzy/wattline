# Tasks

## 1. Settings and scheduled collection

- [x] 1.1 Extend SQLite and the global API. Verify legacy data and callers, policy precedence, stale writes and failed transactions with pytest.
- [x] 1.2 Apply the policy between scheduled probes, retiring private transports when disabled. Verify full collection after a live switch with isolated OpenSSH.

## 2. Dashboard and documentation

- [x] 2.1 Extend the localized global dialog. Verify loading, cancel, save, inherit, stale-edit recovery, failure and persistence with the existing Chromium checks.
- [x] 2.2 Document the settings precedence, live behavior and upgrade and rollback procedure in the README.

## 3. Verification and handoff

- [x] 3.1 Run repository regression, browser, OpenSpec strict and diff checks. Record commands, outputs and limitations in verification.md.
- [x] 3.2 Independently replay and review the implementation in AN-260. [Verification](verification.md#independent-review)
- [x] 3.3 Integrate the independently approved change into main and verify the remote SHA. [Verification](verification.md#main-integration)
