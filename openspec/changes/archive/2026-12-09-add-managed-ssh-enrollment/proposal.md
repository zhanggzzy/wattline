## Why

AN-367 implements the approved AN-365 v1.1 design. A native or Compose instance should be able to enroll supported Linux monitoring accounts without mounting an operator's personal OpenSSH credentials.

## What Changes

- Generate and reuse a dedicated instance key under persistent data. Leave existing external and Windows nodes on their current path.
- Verify a target's host fingerprint before using a one-time password to install only the instance public key. Register only after key-only identification and a usable first collection.
- Distinguish enrollment failure stages and possible residual target authorization. Removal remains local, with an explicit warning about the public key.
- Exclude automatic revocation, queues, rotation, privilege changes and deployment work.

## Capabilities

### New Capabilities

- `managed-ssh-enrollment`: Persistent dedicated credentials, verified one-time enrollment and key-only sampling for Linux.

### Modified Capabilities

- `machine-registry`: Local removal confirmation for managed sources, without touching target authorization or managed trust.
- `server-access`: Persist managed SSH state in the existing data mount alongside optional read-only external credentials.

## Impact

New opt-in API for credential installation and a default managed choice in the Linux add dialog. Existing registration API payloads remain external by default. No SQLite schema or Compose volume change. **BREAKING for downgrade after managed enrollment:** restore an upgrade-time backup before running binaries that do not recognize managed registration records.
