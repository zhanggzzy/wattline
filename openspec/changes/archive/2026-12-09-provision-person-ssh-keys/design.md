# Design

## Context

AN-384 implements AN-380 v1.3 (design SHA-256 d0cd5c6bf8e99692147795e9861821cbe036cecf9842fc117b6d3558570a9e08). Baseline c2b7c7f3268a038300bd1b89789bc7c07d3d07ca. Current assignment is keyed by projected primary history key, while verified observations and registration identities are source-specific.

## Goals / Non-Goals

Keep access grants distinct from assignments and managed monitoring credentials. No new authentication infrastructure, remote key deletion, system account creation, deployment, or SSH connection to real machines during development.

## Decisions

1. Add independent SQLite structures for keys and fingerprint ownership, source generations and bindings, captured projection epochs, one-time previews, per-slot ledger and per-key per-round jobs. Reuse assignment change revisions and the existing settings lock and database writer for atomic confirmation and cache updates. Never use history_key as registration generation.
2. Synchronize eligibility on relevant inventory/observation transitions, comparing the canonical source and complete projected membership rather than refreshing on every metric change. Require positive host observation before enablement; never inherit or revive a binding on a different source.
3. Persist queued and sending boundaries with slot version increments. Compare exact key identities and use snapshot endpoint values. Serial local worker and remote account lock avoid competing writes. Recover sending as uncertain, retaining older evidence. Only terminal proven no-write results are safe failures. Read-only evidence and manual confirmation check expected version and exclude matching in-flight jobs.
4. Isolate SSH with dedicated identity, no agent or external config, strict known hosts and fixed command protocol. Run a root-managed helper as the unprivileged login account, not as root. Fully inspect relevant files, never write operator authorization files, and use atomic replacement and readback. Operators provision and verify effective sshd settings out of band.
5. Preserve snapshots for lookup after object removal. Existing assign-only routes do not call provisioning. Add explicit UI controls on people and machines plus an independent history surface.

## Risks / Trade-offs

- Local transport termination cannot prove remote termination. Mark uncertain and require affirmative operator verification before clearing residue.
- Readers need not resolve deleted inventory identities. Endpoint changes and re-enrollment create distinct slots, while same remote account and fingerprint block an unsafe cross-slot regrant.
- The network boundary applies to all writers equally. Leave the feature disabled unless all reachable write paths are restricted to trusted SSH-grant operators.

## Migration Plan

Add an atomic SQLite version migration and preserve prior data without inferring grants. Default off. For binary rollback restore a consistent pre-upgrade SQLite backup, tracking any later remote grants separately; rollback never revokes access.
