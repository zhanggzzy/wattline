## Why

AN-415 replaces the independent SSH preview and confirmation with the ordinary assignment save. People and machine pages need a shared history of evidenced Wattline writes, distinct from current assignments or access.

## What Changes

- Allow editing multiple SSH public keys from the people list and person detail.
- On trusted compute assignment saves from machine detail or canvas, enqueue enabled keys only for newly added people. Do not backfill existing assignments or revoke on removal.
- Preserve target and HTTP trust boundaries. Persist dispatch intent with the assignment and distinguish failed, pending, uncertain, externally present and verified Wattline writes.
- Show the same evidenced, aggregated people–machine history, last delivery and last release on both sides, with one read-only pair timeline.
- **BREAKING** Remove the standalone preview and confirmation API and UI. No second platform identity, feature flag, or deployment change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `person-ssh-provisioning`: assignment-driven dispatch and bilateral usage history.

## Impact

Compute assignment API and views, canvas submit, SSH grant coordinator and ledger, SQLite schema, synthetic browser and isolated OpenSSH fixtures. Existing ledger data remains historical. No historical assignments trigger writes during upgrade.
