## Context

The application middleware already enforces the configured site boundary. A second gate in the grant API and assignment path infers privilege from loopback, Basic configuration, or private HTTPS configuration. The browser mirrors that decision via `can_manage`. Thus the same person can save a roster from ordinary HTTP without triggering the normal grant workflow.

## Goals / Non-Goals

Keep a single admission decision for all site operations, while continuing to validate same-origin JSON writes and positive remote target evidence. Do not alter deploy settings, access middleware, the target transport, helper, schema, evidence states, or the timeline.

## Decisions

- Remove the SSH-specific access function, API flag, UI branches and service boolean instead of setting them permanently true. Assignment services use the same existing pre-dispatch eligibility path, including target evidence checks and atomic enqueue, for every accepted compute assignment.
- Preserve availability checks and conditional target forms based on actual eligibility and verified bindings. Those conditions describe the operation, not the caller.
- Verify both the old and new behavior with synthetic non-loopback direct HTTP. Exercise real browser requests, separately from isolated OpenSSH verification, so the browser sees actual site responses and the SSH fixture proves remote writes and read-back.

## Risks / Trade-offs

Direct HTTP without a configured authentication boundary grants edit rights to anyone whom the deployment already admits. Document this explicitly alongside existing bind, routing, firewall and optional authentication settings. HTTP does not encrypt traffic. Neither the HTTP boundary nor the target trust boundary is removed.

## Migration Plan

No setting or data migration. Upgrading and reading do not enqueue historical assignments. Rollback restores the old application gate but does not revoke any already installed remote keys.
