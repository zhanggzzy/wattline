# Design

## Context

The sampler currently decides whether to create a private OpenSSH transport at task startup. The existing Global configuration dialog saves idle-memory settings through a SQLite singleton and an authenticated, same-origin API.

## Goals

Keep a single global configuration transaction, retain the existing per-machine sampling schedule and apply the persisted policy before the next probe chooses its transport.

## Decisions

- Add a nullable boolean column to the existing global row. Use field presence to distinguish an omitted write from a request to clear an override. Resolve the three layers with the same precedence helper used for idle-memory settings. The JSON layer tracks field presence so an explicit `true` is distinguishable from the built-in default.
- Use the existing settings lock and cancellation-safe writer. Persist before updating memory. The browser submits changed fields with the revision it rendered. The service checks the revision under the lock, and changes it on a successful mutation. The token is scoped to a service process, so a page held across restart must also reload. The old API write and response shape remains available for idle-only clients without a revision.
- Each eligible sampler serializes its collection and private-transport cleanup. After a successful disable, in-flight reused probes can finish within the existing timeout. Closing their masters uses the same sampler locks, after which the save returns. Probes beginning after publication use the new policy. Enabling makes private transport available to the next poll.

## Risks / Trade-offs

- Disabling may wait for an in-progress probe and the bounded SSH exit request. The sampler retains its history, cadence and CPU baseline through the change.
- A stale edit may conflict with an unrelated global change. The dialog reloads the saved values, and the operator can retry against the current revision.

## Migration Plan

Advance the SQLite schema with a nullable column. Old data starts in inherit mode, preserving any startup JSON policy. Restore a consistent pre-upgrade data backup to return to the previous schema and put the desired value in startup JSON for the JSON-only release.
