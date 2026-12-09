# Proposal

## Why

AN-384 implements the approved AN-380 v1.3 workflow. Assignment currently only records responsibility, so operators install SSH keys separately and cannot trace authorization after assignment or inventory changes.

## What Changes

- Register multiple validated Ed25519 public keys per person.
- Explicitly preview and confirm assignment plus delivery for newly assigned people, or delivery for existing assignees.
- Provision only verified, explicitly bound Linux targets through a separate restricted OpenSSH identity and append-only platform file.
- Keep attempt history and versioned authorization slots accessible from both sides and after deletion. Removal remains manual.
- Offer copyable strict SSH connection details. Preserve all existing assignment-only paths, existing records and server access modes. Feature defaults off.

## Capabilities

### New Capabilities

- `person-ssh-provisioning` — Key ownership, explicit grants, restricted writes, durable authorization evidence and manual reconciliation.

### Modified Capabilities

None. Existing assignment, collection enrollment, and access contracts continue unchanged.

## Impact

Additive SQLite migration, HTTP and UI controls, optional dedicated instance identity path, and a Linux forced-command helper. Acceptance requires strict validation, synthetic database race and compatibility tests, browser checks, and isolated Linux OpenSSH. No deployment, remote repository writes, or automatic revocation.
