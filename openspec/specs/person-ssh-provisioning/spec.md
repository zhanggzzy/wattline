# person-ssh-provisioning Specification

## Purpose

Track explicitly granted SSH public-key access independently of advisory machine assignments.

## Requirements

### Requirement: Directory key ownership

People SHALL support multiple ordinary single-line OpenSSH public keys recognized by the local OpenSSH implementation, without an application-level key-type or bit-count allowlist. Registration SHALL keep canonical key text, SHA-256 fingerprint, stable ID, optional device note and activation times. Fingerprints SHALL have only one owner instance-wide.

#### Scenario: Paste an ordinary OpenSSH public key
- **WHEN** a person registers a single line of plain `.pub` text that local OpenSSH recognizes, including a supported RSA, Ed25519 or ECDSA key
- **THEN** registration accepts the text without requiring a file upload and excludes its comment from the stored key
- **AND** the same key with differing spaces or comments is identified by the same fingerprint

#### Scenario: Invalid or retained keys
- **WHEN** a private key, certificate, option-prefixed, multiline or malformed key is submitted
- **THEN** registration rejects it without echoing the input
- **WHEN** another person registers a fingerprint after the original owner disabled it or was deleted while any related authority remains unresolved
- **THEN** the request fails until ownership can be released after all relevant endpoints are confirmed removed

### Requirement: Explicit host-source target binding

Only a current primary Linux SSH compute source with positive host-scope observations SHALL qualify. A binding SHALL pin the host, port, non-privileged account and host public key to a durable registration generation. Verifying the target SHALL require working read-only access to the restricted endpoint with the shared key, without sending a person key.

#### Scenario: Projection or endpoint changes
- **WHEN** source membership, primary source, host eligibility or binding changes
- **THEN** old previews and queued attempts cannot write, even if the previous values return
- **AND** no binding is migrated to a new primary or registration; ordinary metric refreshes cause no invalidation
- **AND** conflicting active endpoints or multiple effective bindings block writes; replacing an endpoint retains the old slot

#### Scenario: Unverified or unsupported target
- **WHEN** a source is ineligible, has no verified endpoint, or the restricted helper cannot prove access with exactly one shared platform authorization in its checked files
- **THEN** verification or grant preview is denied without a person-key write

### Requirement: Atomic exact preview and confirmation

A short-lived single-use server preview SHALL fix the action, proposed assignment, current assignment revision, projection and binding revisions, candidate key-set revisions and exact keys. Confirmation SHALL accept only the preview ID and transact validation, optional assignment, consumption and enqueue together.

#### Scenario: Newly assigned and previously assigned people
- **WHEN** A is already assigned and B is added through save and provision
- **THEN** only B's enabled keys are previewed; A uses separate explicit provisioning without changing assignment
- **WHEN** any relevant state changes, including changes that revert to previous values, or confirmation is repeated or expired
- **THEN** the server returns 409 without editing assignments or creating tasks

### Requirement: Durable sending boundary and per-attempt evidence

The worker SHALL atomically revalidate eligibility, then persist sending and increment the slot version before SSH. Enqueue SHALL also increment the version. The worker SHALL never replace confirmed keys or automatically retry a possibly sent attempt.

#### Scenario: Cancellation and uncertain remote writes
- **WHEN** cancellation wins before sending
- **THEN** no remote write takes place
- **WHEN** the connection is lost after possible write or the process restarts in sending state
- **THEN** the attempt becomes possible residue and does not automatically resend; live local children are reaped before settlement
- **AND** proven pre-write failures cannot hide earlier authorization
- **AND** late responses settle only their own attempt and cannot override newer current state

### Requirement: Restricted Linux OpenSSH writes

For grants and remote inspection Wattline SHALL use only the binding's pinned host key and the instance-managed platform identity. It SHALL ignore user SSH config, agents and password fallback. The fixed target account's forced command SHALL serialize writes, modify only the dedicated platform authorization file atomically, preserve other lines, and read back the granted key.

#### Scenario: Deliver a recognized plain key
- **WHEN** a confirmed ordinary public key is also recognized by the target OpenSSH implementation
- **THEN** the helper accepts the same canonical key and uses the same fingerprint convention for the write and read-back
- **AND** registration and provisioning do not modify the target's SSH authentication policy or enable RSA/SHA-1

#### Scenario: Existing or malformed authorization
- **WHEN** the requested fingerprint exists in the operator's authorization file, including lines with quoted options
- **THEN** the system records external authority and does not append or relax the key
- **AND** if the platform file also contains the key its state remains visible
- **WHEN** the helper cannot safely parse or check a configured authorization source
- **THEN** it refuses the write

### Requirement: Durable bilateral ledger and manual removal

Both views SHALL read the same ledger, retaining endpoint and person snapshots after deletion. Slot identity SHALL include registration generation, canonical endpoint, host fingerprint, account and user key fingerprint. Historical lookups SHALL survive deleting both sides.

#### Scenario: Old authority and out-of-date verification
- **WHEN** an older slot may still own the same key on the same remote account
- **THEN** another slot cannot regrant it until reconciled
- **WHEN** a verification version is stale or a matching task is queued or sending
- **THEN** manual confirmation and remote evidence updates return 409
- **WHEN** an operator confirms the remote entry is gone and any uncertain writer has stopped
- **THEN** the same record, including an external-only entry, becomes confirmed removed in both views
- **AND** read-only absence alone, unassignment, disabling, or deletion never automatically removes or confirms the remote key

### Requirement: Strict connection information

Eligible bound machine details SHALL offer copyable strict OpenSSH command and config with a controlled alias, pinned host fingerprint and known-hosts line. The UI SHALL explain key verification and placement above earlier matching defaults.

#### Scenario: Non-default port or IPv6
- **WHEN** copying connection details for a bound target
- **THEN** the template uses validated host, port and user fields and follows OpenSSH host formatting

### Requirement: Default provisioning on trusted instances

Provisioning SHALL be available without an instance or target feature switch. Management writes SHALL require the existing Host, Origin and JSON boundary and a trusted local or authenticated management entry. Remote dispatch SHALL also require a verified eligible target, exact preview and explicit confirmation.

#### Scenario: Ordinary saves and untrusted entry
- **WHEN** an operator makes ordinary assignment, canvas or enrollment changes
- **THEN** the existing workflow continues without sending keys
- **WHEN** an unauthenticated remote client uses the ordinary HTTP dashboard
- **THEN** remote authorization management writes are denied

### Requirement: One platform authorization on a dual-function Linux target

When a target provides both functions, a single restricted authorization of the same Wattline SSH key SHALL support collection and explicit grants to the fixed non-root account. The target SHALL accept only fixed probe and grant operations for that authorization, without arbitrary commands or forwarding. People SHALL use their own private keys for login.

#### Scenario: Monitor, explicitly grant, and log in
- **WHEN** the verified Linux target has one dual-function platform authorization and a pinned grant binding
- **THEN** the same platform key can collect and confirm a person-key write and read-back
- **AND** the person can log in with their own key without adding another platform authorization or changing a manual authorization

#### Scenario: Install or upgrade a monitoring-only target
- **WHEN** a target still has its existing collection-only layout
- **THEN** collection still works and the target does not gain a Wattline grant route
- **AND** the unsupported grant endpoint cannot be verified

### Requirement: No delivery when upgrading from separate provisioning credentials

Wattline SHALL ignore legacy grant options, invalidate old previews, and require new verification of old target bindings with the shared platform key. Operators SHALL manually reconcile legacy platform authorizations. Wattline SHALL NOT add or remove remote platform or person authorizations at upgrade.

#### Scenario: Start with a previously enabled dual-key configuration
- **WHEN** the upgraded controller still has a separate grant identity configured
- **THEN** existing collection and grant history remain available, old queued writes are cancelled before dispatch, and sending attempts remain uncertain
- **AND** explicit operator migration is required before new grants
