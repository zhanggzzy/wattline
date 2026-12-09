# Design

## Context

The reviewed AN-380 controller and helper hard-code Ed25519 for person keys. The helper has a second key-type list for manual sources and already depends on OpenSSH for many of those lines. The host pin and provisioning identity are separate from a person's login key.

## Goals / Non-Goals

- Use the same parser and SHA-256 fingerprint semantics on both sides of the grant protocol.
- Preserve stored keys, confirmed payloads, marker ownership, and supported manual source syntax. No schema, preview, scope, or revocation changes.
- Do not change the controller's SSH transport options or target sshd authentication policy.

## Decisions

- Validate the bare algorithm/blob structure, including matching binary and text algorithm names, before passing stripped, normalized key material to the installed `ssh-keygen -l -E sha256`. OpenSSH validates the key body and supplies its stable public-key fingerprint. Using its parser avoids maintaining our own list or reproducing algorithm-specific checks. Comments and option prefixes are never sent to it.
- For manual and restricted source lines only, keep the existing separate parser for quoted authorization options and allow recognizable certificates there. For each bounded file snapshot, batch bare keys but require one fingerprint per candidate, even with repeated fingerprints. OpenSSH may skip malformed lines and still exit successfully. One process per authorization line would also regress existing Ed25519 reads.
- Enforce canonical protocol material and platform markers before a write. Preserve distinct failed/possible outcomes and do not relax or rewrite external entries. Offload registration parsing from the server event loop and keep it outside SQLite writes.

## Risks / Trade-offs

- Controller and helper use their respective installed OpenSSH implementations. A format known to the controller but not to the helper cannot be written on that target. Parse errors fail closed; sshd still independently decides whether a key may authenticate.
- Deployment and rollback are outside this change. The controller and helper should be upgraded together before enrolling additional key types. An older helper cannot inspect a platform file with a newly supported type. Rolling back does not revoke remote keys.
