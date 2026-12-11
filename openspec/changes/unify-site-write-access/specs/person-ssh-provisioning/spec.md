## MODIFIED Requirements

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

## ADDED Requirements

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

## REMOVED Requirements

### Requirement: Default provisioning on trusted instances

**Reason**: The separate SSH-management trust tier is retired in AN-419.
**Migration**: Use the existing whole-site entry and policies for the same management and assignment actions. No new setting, login or URL is required.
