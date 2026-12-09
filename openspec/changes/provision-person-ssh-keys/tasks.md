# Tasks

## 1. Persistence and authorization

- [x] 1.1 Add migration, key ownership, target generations, and projection/assignment invalidation. Verify synthetic upgrade, duplicate ownership and stable projection behavior.
- [x] 1.2 Implement transactional preview, confirmation, worker transitions, ledger, recovery and manual reconciliation. Verify SQLite races, cancellation, late or uncertain effects, shutdown and history.

## 2. Linux transport

- [x] 2.1 Build the isolated client and restricted atomic helper with operator setup documentation. Exercise against synthetic Linux OpenSSH, including external options, invalid input, host pin and real key authentication.

## 3. Workbench

- [x] 3.1 Wire same-origin APIs and localized people/machine workflows, standalone history and strict copy templates. Test API and browser behavior with synthetic fixtures and run the README browser checks.

## 4. Handoff

- [x] 4.1 Run full pytest, JS and diff checks and pinned OpenSpec strict, recording actual results in the change.
- [ ] 4.2 Independently review exact candidate in AN-383. Implementation handoff keeps this unchecked.
