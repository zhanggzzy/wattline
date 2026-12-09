# Tasks

## 1. Listener and HTTP access

- [x] 1.1 Configure the effective bind and ordinary Host/Origin guard without changing private HTTPS or Basic behavior. Add request and config regression tests and document default exposure and explicit binding in README.

## 2. Archive sessions

- [x] 2.1 Isolate ordinary HTTP archive jobs, status and charts by session. Verify cookie isolation and that one session can browse successive machines without evicting active or other sessions' jobs. Retain HTTPS behavior and document the workspace, transport and cookie limits.

## 3. Compose

- [x] 3.1 Make the health probe follow bind, port and access mode. Update the native and Compose examples, deployment docs, and cover probe behavior with tests.

## 4. Integration and handoff

- [x] 4.1 Run the repository suite, strict and diff checks, and synthetic non-loopback TCP and available local Compose/browser checks. Record reproducible commands, outcomes, baseline, scope and limits in [verification.md](verification.md).
- [x] 4.2 Complete independent review against the local candidate, implementation, access boundary, and verification evidence. See [review and integration](review-and-integration.md).
- [x] 4.3 Integrate the accepted result and verify the remote main SHA through Mika. See [review and integration](review-and-integration.md).

## Workflow follow-up

- After implementation, verification and independent review pass, sync applicable specs and archive with the official skills. Keep the change active during stage 1 and stage 2 review.
