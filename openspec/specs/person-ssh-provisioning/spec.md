# person-ssh-provisioning Specification

## Purpose

Track explicitly granted SSH public-key access independently of advisory machine assignments.

## Requirements

### Requirement: Optional provisioning on trusted instances

Provisioning SHALL default off and SHALL use the existing Host, Origin and JSON write boundary without introducing personal authentication. Enabling requires operator-controlled network access and a separate provisioning identity.

#### Scenario: Turn off provisioning
- **WHEN** provisioning is off
- **THEN** key and target mutations, preview, confirmation, dispatch and remote verification are unavailable, but existing history and manual verification remain available
- **AND** ordinary assignment, canvas changes and enrollment keep their existing behavior without sending keys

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

Only a current primary Linux SSH compute source with positive host-scope observations SHALL be eligible. Each binding SHALL pin a host, port, non-privileged account and host public key to a durable registration generation. Binding enablement SHALL be explicit.

#### Scenario: Projection or endpoint changes
- **WHEN** source membership, primary source, host eligibility or binding changes
- **THEN** old previews and queued attempts cannot write, even if the previous values return
- **AND** no binding is migrated to a new primary or registration; ordinary metric refreshes cause no invalidation
- **AND** conflicting active endpoints or multiple effective bindings block writes; replacing an endpoint retains the old slot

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

Wattline SHALL use only its pinned host key and dedicated identity, ignoring user configuration and agents. The fixed target account's restricted forced command SHALL serialize writes, modify only the dedicated platform authorization file atomically, preserve other lines, and read back the granted key.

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
