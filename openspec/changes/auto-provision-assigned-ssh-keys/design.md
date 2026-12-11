## Context

The confirmed-grant implementation already has a durable queue, restricted SSH helper, target epochs and audit ledger. Machine detail and canvas write through independent storage functions, both under the settings lock.

## Goals / Non-Goals

One server-side addition rule, no new authority for ordinary HTTP or non-primary sources, no SSH inside the save transaction, no revocation and no implicit backfill.

## Decisions

- Call the same enqueue function inside both assignment transactions after computing the delta from persisted assignment state. Collect resulting job IDs and explicit skipped reasons. Trust is determined by the HTTP entry, never by the body. Legacy settings, enrollment and storage edits do not gain remote authority.
- Reuse slots, fingerprint deduplication, and sending settlement. Capture the open assignment span ID for the person rather than the entire roster revision so a second person's edit cannot invalidate the first. Revalidate source generation, binding revision, key set and occurrence before sending. Failed attempts can be retried by a later addition. Uncertainty stays visible and inspectable, not silently retried.
- An already verified binding is used as before. An eligible managed source with no recorded binding can queue a pinned candidate from established collector trust. Verify the fixed endpoint outside SQLite and CAS-bind the candidate under the settings lock before reauthorizing and writing. Never auto-replace a recorded binding.
- Derive both lists and counts from successful job evidence, grouped by person and durable machine identity. Keep the existing lower-level authorization history for inspection. A save can distinguish queued, skipped and known failures immediately, with subsequent states available from the SSH history.

- Read the latest delivery from evidenced SSH completion times and the latest release from the matching assignment spans. Use durable person and machine identities rather than labels. Both views open the same read-only, paged event query. It excludes migrated starts with unknown dates and never infers releases from SSH state. No extra history store or dispatch operation is needed.

## Risks / Trade-offs

- Lost acknowledgement can leave an uncertain attempt. Preserve both its slot and the old writer lockout until read-only inspection or manual reconciliation. A read-only observation is not proof of who inserted a key.
- Targets with only collection or missing trust can save the assignment, but show provisioning was not possible.
- Removing a person prevents a not-yet-authorized send. For an operation already on the wire, unassignment does not undo the remote write.

## Migration Plan

Migrate reviewed v18 by removing unused preview tokens. Keep keys, bindings, attempts and completed ledger, including historically proven writes. Older confirmed jobs retain their original validation. There is no migration for the obsolete dual-key schema and no remote activity on schema opening. Restore the database backup if rolling back to code requiring v18.
