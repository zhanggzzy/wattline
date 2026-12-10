## Why

AN-408 implements the AN-406 decision to remove the second Wattline SSH identity introduced by AN-380. A Linux server that uses both SSH collection and explicit person-key provisioning should need only one Wattline public-key authorization.

## What Changes

- Provision and inspect using Wattline's existing persistent managed collection identity. On a dual-function Linux host, one forced entry dispatches only fixed monitoring and grant operations. People still hold their own private keys.
- Make the workflow available without instance or target feature switches. Require a trusted management request, verified host and account, a working restricted endpoint, explicit preview and confirmation, read-back, ledger and manual reconciliation.
- **BREAKING for existing provisioning**: ignore the old controller options during config-file upgrade. Reverify old targets and cancel their old queued requests without sending them. Migration explicitly replaces the old remote layout. No application-driven remote deletion or new authorization occurs during upgrade.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `person-ssh-provisioning`: a single platform identity, explicit opt-in to a restricted dual-purpose remote entry, and fail-closed legacy migration.

## Impact

Controller configuration and grant transport, Linux forced command, target setup and test fixtures. Current collection-only, external and Windows collection remain compatible. Acceptance requires isolated OpenSSH with one platform authorization, real collection and explicit grant with personnel login, refusal when disabled, untouched manual authorization, and strict and full regression checks. No deployment or automatic revocation.
