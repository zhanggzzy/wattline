# Proposal

## Why

AN-352 adds a supported Docker Compose install for Wattline. The private server already works as a native process, but operators currently have to assemble their own container configuration and work out how to preserve its loopback and storage guarantees.

## What Changes

- Ship a buildable Wattline image, a single-instance Compose service, an empty startup JSON, and an opt-in read-only SSH directory override.
- Document a copy-and-run install, local versus private Tailnet access, inspection and shutdown, and a complete offline backup, upgrade and restore workflow.
- Accept the candidate after a synthetic build and start, an actual loopback-only reachability check, persistence across container recreation, project cleanup, and repository checks. Document platform and integration limits.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `server-access`: add a single-host Compose deployment option that preserves the native loopback, private proxy and single-writer storage contracts.

## Impact

Adds container packaging and deployment documentation. It does not change the Python/HTTP runtime, private server guards, storage schema, native installation, or existing data. It does not import existing Compose projects or change any deployed instance.
