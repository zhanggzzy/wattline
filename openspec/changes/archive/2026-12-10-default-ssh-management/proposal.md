# Proposal

## Why

AN-411 removes the last checkbox that looks like a per-machine SSH management switch. Wattline has no production instances on the retired dual-key design, so maintaining its configuration, database and probe compatibility obscures the current single-key setup.

## What Changes

- Accept SSH target coordinates and a trusted host public key, with no client attestation flag. Saving checks the pinned restricted endpoint without sending person keys.
- On the first explicit preview, reuse verified managed-enrollment connection details when available. Otherwise the SSH panel only asks for the missing target details. Ordinary saves do not provision keys.
- **BREAKING** Remove the old dual-key configuration exceptions, v17 database bridge, standalone old helper command and retired probe allowlist. Keep generic pre-grant database migrations and the current authorization ledger and recovery semantics.
- Require isolated OpenSSH and browser verification of one platform public key, default access, explicit confirmation, and fail-closed access.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `person-ssh-provisioning`: Server-verified target details without a client flag, first-use verification with existing managed trust, and removal of the obsolete dual-key migration contract.

## Impact

Changes the target HTTP input, SSH management form, history schema setup, target command and operator documentation. No new dependencies, operational deployment, or automatic removal of database contents or authorizations.
