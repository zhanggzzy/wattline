# Proposal

## Why

AN-261 follows up on AN-256. Operators can change Linux SSH polling reuse only in the startup file, even though Wattline already exposes a Global configuration dialog for instance-wide settings.

## What Changes

- Offer localized inherit, enable and disable choices in Global configuration, with the effective status and its source.
- Persist a nullable website override. Resolve it before the explicitly configured JSON value and the built-in enabled default.
- Apply successful saves during scheduled collection. A change to disabled retires the private SSH connections without restarting the service or its samplers.
- Verify old SQLite and API compatibility, concurrent edits and save failures with synthetic data, a browser and isolated OpenSSH.

## Capabilities

### New Capabilities

### Modified Capabilities

- `machine-registry` gains a live, persistent instance-wide SSH polling setting through the dashboard.

## Impact

The change extends the global configuration row, snapshot and write endpoint. Existing idle-memory reads and writes retain their contract and inheritance. The updated service migrates existing data. Returning to the previous schema requires the pre-upgrade backup.
