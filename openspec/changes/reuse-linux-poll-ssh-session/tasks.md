# Tasks

## 1. Collection

- [x] 1.1 Implement bounded session exchange and wire it to the eligible sampler. Update the polling documentation and cover protocol limits, renewal and preserved one-shot entry points with focused tests.
- [x] 1.2 Exercise the normal scheduler and persisted samples at ten-second intervals with isolated Linux OpenSSH. Check one authentication, TCP connection and PAM session while enabled, independent sessions while disabled, and failure recovery, trust, identity and resource cleanup.

## 2. Verification and handoff

- [x] 2.1 Run the full suite, syntax checks, strict validation and Git diff checks. Record the actual baseline and verification outputs for patch replay.
- [ ] 2.2 Independently review the replayed patch against the request, specification and test evidence in AN-265.

## Workflow follow-up

- Mika syncs the specification and archives the change after independent review passes.
- The [implementation verification](verification.md) records the local checks and coverage.
