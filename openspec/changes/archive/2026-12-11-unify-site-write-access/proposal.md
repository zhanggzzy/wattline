## Why

AN-419 implements the AN-406 decision that access to Wattline grants the same site-wide edit rights. On baseline `7ea69f29d311940d88a8d875a96e19e4deae362b`, ordinary non-loopback HTTP clients can save allocations, but cannot manage SSH keys or trigger their delivery.

## What Changes

- Use the existing whole-site boundary for person keys, target binding, ledger actions and assignment-triggered delivery. Remove the separate SSH privilege field and its read-only UI.
- Accept valid direct same-origin HTTP from non-loopback clients. Keep existing Host, Origin, JSON, configured whole-site authentication and private HTTPS proxy checks.
- Preserve target eligibility, pinning, the fixed non-root account and restricted remote operations, deduplication, release without revocation and shared history.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `person-ssh-provisioning`: extend the existing site-wide write model to person SSH provisioning and its management UI.

## Impact

**BREAKING** for clients consuming the internal `can_manage` response field or the `untrusted_management` error. People who can already access the instance can now manage keys. No changes to listener, deployment configuration, database schema or SSH protocol. Verify both assignment entry points on plain HTTP and verify the unchanged site and target boundaries on synthetic fixtures.
