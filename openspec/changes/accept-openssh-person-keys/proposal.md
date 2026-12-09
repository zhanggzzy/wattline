# Proposal

## Why

AN-386 updates the reviewed AN-380 baseline: existing RSA keys are common, and users should be able to paste the public key they already have without having to switch algorithms.

## What Changes

- Accept a pasted ordinary single-line OpenSSH `.pub` key recognized by the local OpenSSH implementation, with no Wattline algorithm or bit-count allowlist. Keep file upload, private keys, certificates and authorized-keys options out of the directory form.
- Share key parsing and SHA-256 fingerprinting between registration and the target helper. Preserve external entries and the exact keys confirmed for each write.
- Verify RSA/SHA-2 through registration and a loopback-only Linux SSH login, alongside Ed25519 and ECDSA. Keep the old assignment, ledger, reconciliation and restricted-write checks.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `person-ssh-provisioning`: broaden person-key formats and preserve consistent parsing across registration and all helper sources.

## Impact

The form and invalid-key text change in both languages. The controller and matching Linux helper require their installed OpenSSH public-key parser. No database migration, host-key change, access-boundary change, automatic removal, SHA-1 enablement or sshd configuration change.
