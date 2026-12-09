# Tasks

## 1. Managed SSH transport

- [x] 1.1 Initialize/reuse safe local credentials, implement pinned preflight and one-shot installer, and test malformed state, token lifecycle, idempotency and credential isolation with synthetic data.
- [x] 1.2 Wire dedicated identity and host trust into fresh and reusable probes, and cover refusal of alternative credentials.

## 2. Enrollment and operator flow

- [x] 2.1 Add access-protected managed endpoints, verify both probes before storage and test failure stages, retention hints, database rollback and strictly local removal.
- [x] 2.2 Add localized managed Linux enrollment and local removal UI, keeping existing external/Windows paths, and verify the synthetic browser workflow and password clearing.
- [x] 2.3 Document supported enrollment, Compose coexistence and backup/rollback behavior.

## 3. Verification and handoff

- [x] 3.1 Record implementation verification, regression suite, Compose compatibility, browser checks, strict and diff checks in [verification.md](verification.md), with limitations.
- [ ] 3.2 Independent reviewer verifies the actual candidate, change and test evidence.
- [ ] 3.3 Mika integrates the reviewed candidate and verifies the remote main SHA.

## Workflow follow-up

- Synchronize and archive after required verification and independent review.
