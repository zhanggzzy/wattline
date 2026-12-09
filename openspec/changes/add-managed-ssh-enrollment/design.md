# Design

## Context

AN-365 v1.1 is the approved design for AN-367 (attachment SHA-256 `ab413b5c9892cc51d6a11df8f24cf4a95c617925513e243a5e288ac006548132`). AN-364 reviewed the design, not the implementation. Existing collection trusts local OpenSSH configuration and the registry stores each registration as JSON in SQLite.

## Goals / Non-Goals

Keep the current transport for external Linux and Windows. Isolate managed Linux handshakes, use existing probe and registry semantics, and perform no remote operation on removal. No automatic revocation, rotation, account policy changes or recovery state machine.

## Decisions

- Start with a single ED25519 pair in the existing data directory. Generate in a staging directory, check ownership/type/modes and public/private match, and never replace an existing key. Managed failures do not disable external nodes.
- Protect both new JSON endpoints with the existing write access checks. Scan without credentials, accept an explicit operator confirmation for unknown keys, and bind a five-minute single-use server token to the host, account and scanned key. Stop on conflict with trusted data. Use only a request pin during installation and pre-save probes.
- Use packaged OpenSSH askpass with a private one-shot Unix socket. Only `ssh-copy-id` receives the socket location and deliberately isolated temporary HOME. Allow its dedicated-key precheck so re-enrollment can avoid writing an existing key. Discard raw SSH output instead of passing it across the API.
- Run dedicated-key identification and first probe outside the settings lock, within the existing collection limit. Require public-key authentication and the existing usable-metrics predicate, using minimal checks if monitoring is disabled. Serialize competing managed submissions for the same host with an in-memory exclusion, not a queue.
- Recheck conflicts under the settings lock, atomically persist host trust, then save the registry. On storage failure restore only the trust change attributable to this request. Use the same managed transport options for subsequent one-shot and reusable polling sessions. No remote compensation after any result.
- Add a Linux managed form with fingerprint confirmation and localized stage errors. Retain external Linux and Windows options and the existing settings API.

## Risks / Trade-offs

- A valid password may write the public key before a disconnect, crash or storage failure. Report this possibility and leave target cleanup to the operator. A crash can also leave local trust before the database commit.
- A normal Linux SSH server, standard authorized-keys file, direct DNS/IP on port 22, and usable probe environment are required. Retain external enrollment for other cases.
- Separate per-instance backup material is sensitive even though the public key and fingerprints are not. No claim of immediate password memory erasure.

## Migration Plan

No SQLite schema or Compose mount changes. Older registration JSON stays external. Keep the complete stopped-service backup. To downgrade after a managed node was added, restore the pre-upgrade backup before running the old binary.
