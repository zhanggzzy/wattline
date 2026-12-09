# managed-ssh-enrollment Specification

## Purpose

Let a Wattline instance enroll supported Linux monitoring accounts with a short-lived password and perform subsequent monitoring using only its dedicated SSH key and verified host identity.

## Requirements

### Requirement: Persistent dedicated instance key
Wattline SHALL create an instance-local SSH key pair on startup when neither key exists, protect its private key and reuse the valid pair across restarts. Invalid or incomplete credentials SHALL disable managed enrollment without replacing the pair or changing external SSH collection.

#### Scenario: Restart then encounter damaged credentials
- **WHEN** an instance restarts with its data directory and later discovers an incomplete or unsafe pair
- **THEN** it first reuses the same valid key, then reports managed SSH unavailable without overwriting the private key or changing external SSH collection

### Requirement: Explicit host trust before installation
Managed Linux enrollment SHALL bind a short-lived, single-use confirmation to the observed host key and destination. New fingerprints SHALL require operator confirmation. Installed trust SHALL NOT be silently replaced.

#### Scenario: New, changed, or replayed fingerprint
- **WHEN** the operator checks a new target, a known host with a replacement key, or submits an expired or used confirmation
- **THEN** the new fingerprint requires explicit confirmation while changed or stale evidence prevents the password from reaching the SSH target

#### Scenario: Host changes between preflight and enrollment
- **WHEN** the host presents a different key at the installation handshake
- **THEN** Wattline aborts before giving the target the password and does not register it

### Requirement: Single-use password installation
Wattline SHALL send the password only for the explicit installation of its own public key at the verified target. It SHALL NOT persist or echo the password or put it in process arguments or environment variables. The dialog SHALL explain its one-time use and clear the input after submission or closure.

#### Scenario: Invalid request or authentication failure
- **WHEN** the installation request is malformed or the target rejects password authentication
- **THEN** no registration is saved and the error does not include the supplied password or raw SSH output

### Requirement: Key-only identification and usable initial collection
Wattline SHALL require dedicated-key identification and a first usable monitoring sample with matching machine identity and boot evidence before saving a managed registration. Subsequent SSH collection SHALL use only the same dedicated identity and verified host trust, without external credentials or password fallback.

#### Scenario: Different identity can log in or metrics are absent
- **WHEN** only an external key can log in, or a dedicated-key login does not produce a matching usable initial sample
- **THEN** Wattline does not register the machine and does not fall back to the external key

#### Scenario: Partial enrollment
- **WHEN** installation can have written the public key but initial collection or local persistence fails
- **THEN** Wattline reports the failed stage, that this operation did not register the machine, and that the target can retain the key without automatic remote rollback

#### Scenario: Legacy enrollment
- **WHEN** a machine uses the previous enrollment API or an existing registration without a managed mode
- **THEN** the established external SSH behavior remains in effect, including Windows enrollment
