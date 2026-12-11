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

#### Scenario: Edit keys in both views
- **WHEN** a user admitted by the configured site boundary opens the people list or person detail
- **THEN** either page can open the person's multi-key editor
- **AND** registration or disabling does not send or revoke keys on any target

### Requirement: Explicit host-source target binding

Only a current primary Linux SSH compute source with positive host-scope observations SHALL qualify. A binding SHALL pin its endpoint, non-privileged account and host public key to a durable registration generation. The server SHALL verify the pinned restricted entry with the shared key without sending any person key. The client SHALL NOT assert verification.

#### Scenario: Projection or endpoint changes
- **WHEN** source membership, primary source, host eligibility or binding changes
- **THEN** old queued attempts cannot write, even if the previous values return
- **AND** no binding is migrated to a new primary or registration; ordinary metric refreshes cause no invalidation
- **AND** conflicting active endpoints or multiple effective bindings block writes; replacing an endpoint retains the old slot

#### Scenario: Unverified or unsupported target
- **WHEN** a source is ineligible, lacks trusted target information, or the restricted helper cannot prove access with exactly one shared platform authorization in its checked files
- **THEN** the assignment is saved with an explicit provisioning failure without a person-key write

#### Scenario: Save target details
- **WHEN** a user admitted by the configured site boundary saves the endpoint and independently obtained host public key
- **THEN** Wattline checks the pinned host and restricted entry before recording the binding
- **AND** the form and API require no verification flag and the check does not write a person key

### Requirement: Durable sending boundary and per-attempt evidence

The worker SHALL atomically revalidate eligibility, then persist sending and increment the slot version before SSH. Enqueue SHALL also increment the version. The worker SHALL never substitute keys selected during assignment or automatically retry a possibly sent attempt.

#### Scenario: Cancellation and uncertain remote writes
- **WHEN** cancellation wins before sending
- **THEN** no remote write takes place
- **WHEN** the connection is lost after possible write or the process restarts in sending state
- **THEN** the attempt becomes possible residue and does not automatically resend; live local children are reaped before settlement
- **AND** proven pre-write failures cannot hide earlier authorization
- **AND** late responses settle only their own attempt and cannot override newer current state

#### Scenario: Independent assignments
- **WHEN** another person is subsequently added or a different person is removed
- **THEN** a still-assigned person's queued key remains valid
- **WHEN** a person is removed and re-added before a queued attempt sends
- **THEN** the old assignment occurrence cannot authorize sending

### Requirement: Restricted Linux OpenSSH writes

For grants and remote inspection Wattline SHALL use only the binding's pinned host key and the instance-managed platform identity. It SHALL ignore user SSH config, agents and password fallback. The fixed target account's forced command SHALL serialize writes, modify only the dedicated platform authorization file atomically, preserve other lines, and read back the granted key.

#### Scenario: Deliver a recognized plain key
- **WHEN** an enabled ordinary public key is also recognized by the target OpenSSH implementation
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

### Requirement: One platform authorization on a dual-function Linux target

When a target provides both functions, a single restricted authorization of the same Wattline SSH key SHALL support collection and assignment-triggered grants to the fixed non-root account. The target SHALL accept only fixed probe and grant operations for that authorization, without arbitrary commands or forwarding. People SHALL use their own private keys for login.

#### Scenario: Monitor, explicitly grant, and log in
- **WHEN** the verified Linux target has one dual-function platform authorization and a pinned grant binding
- **THEN** the same platform key can collect and confirm a person-key write and read-back
- **AND** the person can log in with their own key without adding another platform authorization or changing a manual authorization

#### Scenario: Install or upgrade a monitoring-only target
- **WHEN** a target still has its existing collection-only layout
- **THEN** collection still works and the target does not gain a Wattline grant route
- **AND** the unsupported grant endpoint cannot be verified

### Requirement: Provision on saved assignment additions

An accepted save from machine detail or the canvas SHALL persist assignment changes and dispatch intent atomically and perform SSH outside the transaction. Only enabled keys of actual additions to a compute machine SHALL be selected. Pending and unsuccessful delivery SHALL be distinguished from confirmed writes and SHALL NOT undo a committed assignment.

#### Scenario: No additions
- **WHEN** a user edits a draft, loads a page, saves an unchanged roster, edits a key, removes an assignee or upgrades existing state
- **THEN** no key is sent or revoked for that action

#### Scenario: Repeat addition and failure
- **WHEN** a person is added again
- **THEN** pending or already evidenced entries for the same target, account and fingerprint do not get a duplicate dispatch
- **AND** a proven pre-write failure can be retried by a later actual addition, while uncertain attempts remain available for read-only inspection and are not automatically resent
- **AND** a failure or ineligible target is visible without rolling back the assignment

### Requirement: Evidence-backed usage lists

People and machine views SHALL derive their historical counterpart lists from the same durable records of evidenced Wattline writes, grouped by person and machine. These lists SHALL NOT claim current access or include purely external, pending, failed or uncertain-only entries.

#### Scenario: History survives assignment removal
- **WHEN** a person had multiple keys written by Wattline and is later unassigned
- **THEN** the person and machine remain listed once on each other's history
- **AND** neither page presents that as current authorization

### Requirement: Bilateral assignment and delivery timeline

Both usage lists SHALL show the most recent evidenced Wattline key delivery and the most recent recorded assignment release for each pair. The release SHALL come from a matching assignment span end and SHALL be unknown when no such end is recorded.

#### Scenario: Release and reassign
- **WHEN** a person is assigned, receives a key, is released and is then assigned again without a new key write
- **THEN** both views show the first delivery and the previous release
- **AND** the shared timeline shows the two assignments, one delivery and one release as different event types
- **AND** the timeline identifies the recorded date range, allows viewing older retained events, and states that releasing an assignment does not revoke SSH access

#### Scenario: Historical dates are unavailable
- **WHEN** an assignment start was not recorded, or a known release cannot be linked by stable machine and person IDs
- **THEN** the system does not invent a time or match by display name
- **AND** releasing a person cannot itself create a delivery or revocation event

#### Scenario: A chart and exact list represent the same pair history
- **WHEN** either usage list opens the shared read-only timeline in a wide container
- **THEN** both entries show the same chronological scale with separately labeled assignment spans and actual delivery points
- **AND** a release closes its originating span at the recorded time while reassignment starts another span
- **AND** the presentation distinguishes open, overlapping, clipped and unknown-start intervals without inventing dated events
- **AND** exact time and event type remain available without pointer hover.

#### Scenario: The chart cannot fit or history is still loading
- **WHEN** a narrow container or increased text size prevents a readable chart, or the user requests older retained events
- **THEN** the same exact dated event list remains usable with the keyboard and provides a way to load older records
- **AND** the view distinguishes loading, no returned events, failure and records not yet loaded.

### Requirement: Default provisioning within the site access boundary

Provisioning SHALL have no instance or per-target feature switch. Site-admitted clients SHALL have the same edit rights for SSH management as for other operations. The configured site admission and existing Host, Origin and JSON constraints SHALL still apply. Dispatch SHALL require an eligible pinned target and restricted entry.

#### Scenario: Direct HTTP on the existing site entry
- **WHEN** a non-loopback client admitted by the site's direct HTTP boundary sends a valid same-origin JSON write
- **THEN** the client can edit person keys and target settings and can trigger normal delivery by saving an actual assignment addition from machine detail or the allocation canvas
- **AND** no secondary role, authentication, HTTPS requirement or entry switch is applied

#### Scenario: Site boundary rejects the write
- **WHEN** the request fails existing authority, browser origin, JSON, or configured whole-site authentication checks
- **THEN** no key, target or assignment mutation or dispatch is performed

#### Scenario: First assignment with managed SSH trust
- **WHEN** an admitted client adds a person with a key to an eligible managed source with no recorded binding and matching established host trust
- **THEN** the dispatch checks the restricted entry without sending the person's key
- **AND** sends the person key only if pinned verification succeeds and the recorded assignment and target are still valid
