# Design

## Context

The reviewed base is `603cf58610a973d69f2c6f07bb481246d95888d7`. A target form currently asks for a Boolean before the server independently runs the actual pinned read-only check.

## Goals / Non-Goals

Make SSH management accessible without an activation step. Retain the existing local/authenticated boundary, eligible primary Linux source, explicit preview/confirmation, write worker, historical ledger and reconciliation. Do not change real instances or automate target policy changes.

## Decisions

- Remove the Boolean from HTTP and binding methods. Only the server can record successful verification, after using the existing pinned and restricted read-only transport. Keep generation, projection and target epoch checks across asynchronous verification.
- On an explicit preview with no stored binding, reuse the registered managed host and account, the collection port and trusted managed host key. If the registration also has a recorded fingerprint, require it to match. Do not derive a pin from key discovery or interpret an arbitrary external SSH alias as a trusted destination. Never silently restore a deleted verification, replace an existing binding or reach out on a GET.
- For external or incomplete trust, allow the operator to submit the SSH coordinates and independent host pin directly. This can also explicitly correct or replace previously saved details. Clearing an existing binding is for correcting the local target, not a feature switch, and must still invalidate pending authorizations.
- Install the current grant schema directly on fresh and pre-grant databases. Keep existing v18 stores and generic pre-grant migrations. Reject v17 without changing its contents. Remove the retired exact probe prefix and old dedicated helper entry point. The combined endpoint runs only the installed probe and grant protocol.

## Risks / Trade-offs

- A monitoring-only target can remain in collection use, but read-only verification fails if there is no restricted grant route. Fail closed, including when its host key changes.
- First preview may need a network round trip. Subsequent previews use the existing binding and the worker still pins every connection. Ordinary saves do not trigger a grant.
- Controller and restricted probe package must match. No mixed-version path is maintained.

## Migration Plan

No dual-key migration. Use matching current packages and the one restricted platform authorization for new target setups. The existing current ledger, person key suspension and manual reconciliation stay intact.
