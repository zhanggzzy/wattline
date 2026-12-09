# machine-registry Specification

## Purpose

Records durable operator-supplied registration metadata for each monitored machine so the workbench can show who is currently responsible for an environment without confusing it with collected process ownership.

## Requirements

### Requirement: Optional assigned user per machine

A registered machine SHALL support zero or more distinct people from the shared directory for both new and existing resources. Its detail view SHALL expose the assignee editor in the real Configure dialog (`#machine-dialog` -> `#machine-assignment-section` -> `#assignee-dialog`) regardless of collection status, keeping general settings saves isolated from separately edited assignees and keeping node removal behind `#remove-dialog` confirmation.

#### Scenario: Record and clear a value
- **WHEN** an operator selects several directory entries, saves, removes one and later saves an empty selection
- **THEN** each save reports the current set of distinct people for that machine, zero-person save succeeds without an empty-selection error, and the editor provides access to directory maintenance

#### Scenario: Existing machine after upgrade
- **WHEN** a machine has no assignment and the operator opens its assignee editor
- **THEN** no people are selected and the reported count is zero until the operator makes a selection

#### Scenario: Selection count and controls
- **WHEN** the operator opens the editor, toggles a chip with a pointer or Space, clears the selection, or changes the directory while the editor stays open
- **THEN** the count matches checked people, each native checkbox has its literal person name as its label, decorative marks do not affect its accessible name, selected states are visibly distinct, keyboard focus is visible, and the hit target is at least 44×44 CSS px

#### Scenario: Unavailable machine
- **WHEN** the machine is offline or monitoring is disabled
- **THEN** the operator can still save or clear its assignees

#### Scenario: Cancel selection changes
- **WHEN** the operator changes the draft selection and cancels
- **THEN** the previous selection remains saved and visible

#### Scenario: Names differing by spacing
- **WHEN** the directory contains names that are identical except for consecutive internal spaces, including at a width where the names wrap
- **THEN** each picker chip keeps its literal text and accessible name, and the wider spacing remains visible

### Requirement: Accessible multi-person pickers

The real `#assignee-dialog` and create-mode `#registration-user` inside `#machine-dialog` SHALL use native checkbox chips (`0..N`, removing `<select id="assignee-mode">`, `<option value="legacy">`, and `<select name="resource_user">`), report the current selection count, and support searching, editing, saving (including `0` people), cancelling, clearing, draft preservation on error or timeout, and directory maintenance with `>= 44x44 CSS px` narrow-screen touch targets.

#### Scenario: Create a machine or edit users when a save fails
- **WHEN** the operator uses the registration or assignee picker and saving fails or times out
- **THEN** the operator retains the draft selection for correction or retry

### Requirement: Assigned user input constraints

Person names SHALL be non-empty single-line text, trimmed to at most 80 characters. ASCII and C1 controls and Unicode line or paragraph separators SHALL be rejected before trimming. Assignment requests SHALL reference distinct existing directory IDs, or an empty list to clear. Invalid requests SHALL preserve saved data.

#### Scenario: Invalid assignment rejected
- **WHEN** a request supplies an unknown or duplicate directory ID
- **THEN** the request is rejected and the previous assignments remain saved

#### Scenario: Invalid assignment entered or pasted into machine settings
- **WHEN** a name contains a control character or line separator at any position, consists only of whitespace, or exceeds 80 characters after trimming
- **THEN** the directory shows a failure, keeps the draft available for correction, and leaves the saved name and associations intact

#### Scenario: Ordinary whitespace still trims
- **WHEN** a directory request supplies a name padded with ordinary spaces around legal text
- **THEN** the stored name is the trimmed legal text

### Requirement: Persistent and machine-isolated assignment

Assignments SHALL persist under stable machine identity and be independently editable from general configuration. A failed write SHALL preserve the previous stored and visible state. Removing a machine SHALL clear its associations and retain shared people and other machines' associations.

#### Scenario: Restart and isolation
- **WHEN** two machines have assignments and the service restarts
- **THEN** each machine reports its own saved list and changing one preserves the other

#### Scenario: Save failure
- **WHEN** persisting an assignment fails
- **THEN** the API reports failure, the editor preserves the draft, and the machine retains its last saved list

#### Scenario: Existing stored settings
- **WHEN** Wattline opens settings persisted before assignment support
- **THEN** the machine loads normally with an empty assignment list

#### Scenario: General settings save
- **WHEN** an operator saves a machine's configuration
- **THEN** its separately edited assignee list stays saved

#### Scenario: Remove and re-enroll a machine
- **WHEN** a machine is removed and re-enrolled under the same stable identity
- **THEN** it starts with no assignees and the directory and other machines keep their records

### Requirement: Assignment is displayed as advisory metadata

The expanded machine list SHALL place assignees immediately after Status and show every assigned name as a read-only chip with localized labels. Machine details SHALL show every assigned name without hover. Narrow layouts SHALL keep assignees and every metric visible. Names SHALL render as literal text. GPU process accounts, process ownership evidence, and SSH login SHALL continue to reflect their existing sources.

#### Scenario: Assigned machine displayed
- **WHEN** an operator views the machine list or details for a machine with multiple assignees including a long name
- **THEN** the column shows each full name as a light read-only chip, while machine details show every full name without hover. The names wrap within their available space without widening the cell, truncating the names, or extending outside the viewport

#### Scenario: Empty assignment
- **WHEN** a machine has no assigned people
- **THEN** its list cell shows the localized unassigned value and no chips

#### Scenario: List column placement
- **WHEN** the operator views the machine list or changes the dashboard language
- **THEN** the assignee column is immediately after Status and the previous duplicate summary under the machine name is absent

#### Scenario: Narrow card
- **WHEN** the machine table reflows to cards in a narrow container
- **THEN** the assignee cell shows its localized field label, wraps every chip, and does not cause horizontal overflow

#### Scenario: Medium container without a fitting table
- **WHEN** the list container is narrower than the seven-column table's full width
- **THEN** the list renders labelled cards, keeps every metric field visible, and neither the list nor the page scrolls horizontally

#### Scenario: Resizing with large metric values
- **WHEN** window or navigation changes resize a list containing long machine names, multiple assignees, and large metric values across the layout boundary
- **THEN** the table or labelled cards keep every metric value and memory usage explanation visible, and neither the list nor the page scrolls horizontally

#### Scenario: Long machine name and address in table mode
- **WHEN** the list renders as a seven-column table in a tight container (around 861 to 1012 CSS px, including expanded 1156/1200 and collapsed 986/1024 CSS px) with a long machine name, address or SSH alias
- **THEN** the machine identity button and its name, address, SSH alias and scope text stay inside the machine column. Truncated text uses a visible in-column ellipsis, the adjacent status badge remains unobstructed, and the button retains its full accessible name and existing navigation, drag-to-reorder and keyboard behavior. Identity text continues to wrap in narrow cards

#### Scenario: Names differing by spacing
- **WHEN** an assigned name contains consecutive internal spaces, including at a width where the name wraps
- **THEN** its list chip keeps the literal text and renders the extra spacing, distinguishing it from a similarly named person

#### Scenario: Untrusted text
- **WHEN** an assigned name contains markup characters
- **THEN** the dashboard displays the literal text without creating elements or executing content

### Requirement: Shared people directory

The dashboard SHALL let the operator add, rename, and delete people in a shared directory. An exact normalized name SHALL identify one directory entry. Renaming SHALL preserve the person's machine associations. A person associated with any machine SHALL be protected from deletion with an explanation to clear the associations first.

#### Scenario: Directory entry reused and renamed
- **WHEN** the same person is selected for two machines and then renamed
- **THEN** both machines show the new name and keep their associations

#### Scenario: Duplicate name and deletion of a linked person
- **WHEN** the operator tries to create or rename to an existing name, or delete a linked person
- **THEN** the operation fails with an explanation and existing names and associations are preserved

#### Scenario: Delete an unused person
- **WHEN** the operator removes a person who has no associations
- **THEN** the person disappears from the directory and from machine selection options

#### Scenario: Enter the directory directly
- **WHEN** an operator selects People in primary navigation or visits its direct route
- **THEN** a standalone list and its existing editing actions are available

#### Scenario: Close the directory editor
- **WHEN** the operator closes the editor after a successful mutation
- **THEN** the underlying list and active assignment views reflect the mutation without a full page reload
- **AND** closing or cancelling with only unsubmitted edits leaves the underlying list unchanged

### Requirement: Upgrade single-person registration

Upgrade SHALL import each non-empty saved `assigned_user` into the directory and associate it with its original machine identity. Exact normalized names SHALL share one directory record. Import SHALL be atomic and repeated startups SHALL neither duplicate entries nor restore cleared associations. Older rows without a value SHALL load with an empty assignment list.

#### Scenario: Existing machine after upgrade
- **WHEN** a pre-upgrade database has same-name assignments on multiple machines and older rows with missing, null or blank values
- **THEN** the matching machines share a directory entry and the other machines remain unassigned

#### Scenario: Migration failure and retry
- **WHEN** upgrade fails after writing part of the migration and the operator starts the service again after the cause is fixed
- **THEN** the failed migration leaves the prior assignments intact and the retry imports each legacy assignment once

### Requirement: Target operating system of SSH registration

The enrollment UI, API, and machine configuration SHALL support Linux and Windows SSH targets. Omitted OS values SHALL resolve to Linux for existing configuration and stored registration. The selected OS SHALL survive reload and appear in the snapshot. Windows enrollment SHALL require public-key login, strict known-host verification, a stable machine identity and an ED25519 host key pinned for future sampling.

#### Scenario: Registration and reload
- **WHEN** an operator enrolls a verified Windows SSH target and restarts Wattline
- **THEN** the reloaded registration uses the Windows probe and the original pinned identity and key

#### Scenario: Identity collision or change
- **WHEN** two aliases identify the same machine and key, or a sampled identity or key differs from the enrolled evidence
- **THEN** duplicate enrollment or the mismatched sample is rejected, preserving existing history

### Requirement: Computing resource classification

The registry SHALL support explicit CPU and GPU classifications. Existing machines SHALL retain IDs and settings. Classification without explicit selection SHALL use positive observations or explicit CPU configuration, with unconfirmed displayed for insufficient evidence.

#### Scenario: Distinguish device details and legacy inventory
- **WHEN** a CPU machine and an existing machine with incomplete GPU inventory are shown
- **THEN** CPU details prioritize CPU and memory with no GPU section, while the existing machine does not become CPU solely because GPU readings are missing.

### Requirement: Shared resource assignment

The dashboard SHALL allow zero or more distinct directory people for new and existing resource assignments without introducing a separate registration status badge or legacy UI gate. Existing `Shared` records SHALL stay visible and survive unrelated updates until explicitly replaced or cleared.

#### Scenario: Switch a legacy assignment explicitly
- **WHEN** an operator replaces or clears a previously `Shared` resource or saves multiple assignees via `person_ids`
- **THEN** the stored assignment updates atomically, unrelated edits preserve legacy `Shared`, and API responses retain read-only `assignment_mode="legacy"` for two or more people without restricting UI editing

### Requirement: Compatible multi-person assignment payloads

Registration and assignee APIs SHALL accept `person_ids`, relax `mode="person"` to accept one or more IDs, remain compatible with legacy `person_id` / `shared` payloads (rejecting mutually exclusive combinations with HTTP 422), and retain read-only derived `assignment_mode="legacy"` when more than one person is assigned.

#### Scenario: A conflicting legacy and new assignment payload
- **WHEN** an assignment request supplies mutually exclusive fields
- **THEN** the API responds with HTTP 422 and preserves the previous assignment

### Requirement: Unified machine detail configuration

Machine details SHALL expose a single configuration entry for editable attributes, monitoring, room placement and assignment. Removal SHALL retain explicit confirmation and existing access checks.

#### Scenario: Open an offline machine
- **WHEN** an operator opens Configure on an offline machine
- **THEN** properties and assignment are reachable and the removal action opens a separate confirmation before any delete request

### Requirement: Evidence-based machine view

The dashboard SHALL project verified same-machine sources as one machine and attach container identifiers or registered source labels. Original endpoint settings, links, identity validation and individually scoped removal SHALL remain available.

#### Scenario: Host and two containers share one verified boot
- **WHEN** Linux observations from the host and both containers pass their pinned identities and report the same kernel boot
- **THEN** navigation and machine details lead to one machine, and its container identifiers or source labels and settings are available on that machine

#### Scenario: Insufficient evidence or a changed boot
- **WHEN** names or addresses match, or sources report different or unknown boot identities
- **THEN** each independently registered source remains separately visible until a shared machine is verified

#### Scenario: A known source becomes unreachable
- **WHEN** a previously matched source fails or the workbench restarts without new samples
- **THEN** the last confirmed match still applies and only fresh readings contribute to current values

### Requirement: Configurable SSH transport reuse for scheduled Linux sampling

Scheduled Linux SSH samples without a Wattline host-key pin SHALL attempt connection and remote session reuse by default. Each new transport SHALL require a trusted SSH host key and public-key login. Each poll SHALL run the configured checks and validate the expected machine identity and boot evidence. Enrollment, identity checks, pinned or Windows sampling, and local sampling SHALL retain their established behavior.

#### Scenario: Consecutive samples on an eligible host
- **WHEN** the effective SSH polling reuse policy is enabled and the authenticated connection and remote session remain usable across scheduled samples of an eligible machine
- **THEN** the polls share that SSH connection and remote session and produce independently validated readings on the existing schedule
- **AND** each sampler exchanges one bounded request and response at a time, under the existing collection deadline and concurrency limit

#### Scenario: Disable reuse explicitly
- **WHEN** the effective SSH polling reuse policy is disabled
- **THEN** scheduled probes use a new SSH connection and remote session per sample with strict host-key verification and public-key login, regardless of other OpenSSH control socket settings

#### Scenario: Reconnect without trusting a replacement key
- **WHEN** a reused connection breaks and a subsequent scheduled poll needs a new connection
- **THEN** the poll can recover at its scheduled time if verification succeeds, rejects an untrusted replacement host key, and verifies fresh machine and boot evidence

#### Scenario: A poll fails mid-session
- **WHEN** the connection fails during an exchange, the probe times out, the exchange is malformed, or the collected identity cannot be verified
- **THEN** Wattline records a failed sample and retires the session without probing again in that scheduled slot
- **AND** subsequent scheduled samples can start a fresh verified session

#### Scenario: Private transport expires or stops
- **WHEN** a connection idles, reaches its renewal age, or reuse stops due to a policy change, disablement, removal, or service shutdown
- **THEN** Wattline bounds idle lifetime and future reuse, owns the connection and session exclusively for the sampler, and closes the applicable local and remote resources
- **AND** scheduled sampling never joins an external OpenSSH master

#### Scenario: A private control socket is unavailable
- **WHEN** the client cannot create or use a control socket
- **THEN** verified scheduled SSH sampling can proceed because it uses a direct session without a control socket

### Requirement: Global dashboard configuration for SSH polling reuse

Global configuration SHALL expose a localized choice to inherit from startup configuration, enable reuse or disable reuse. The dialog SHALL show the saved effective state and its source. A persisted website override SHALL take precedence over an explicit `ssh_poll_reuse` in the startup JSON, which SHALL take precedence over the built-in enabled default.

#### Scenario: Use the startup configuration
- **WHEN** an operator clears the override or opens the dialog after upgrading a database with no override
- **THEN** the effective state follows the JSON value, including an explicit false, or defaults to enabled when the file omits the setting

#### Scenario: Apply and persist a website override
- **WHEN** an operator saves a valid explicit override
- **THEN** the page and later service runs report the explicit setting, including false, and scheduled sampling uses the new policy without a service restart
- **AND** when the new policy disables reuse, Wattline retires its active reusable transports as part of the successful save while preserving full collection

#### Scenario: Cancel, fail or conflict
- **WHEN** an operator cancels, persistence fails, or a submitted page revision is stale
- **THEN** that edit leaves the saved and active policies intact, and a failed or stale save is indicated in the dialog

#### Scenario: Continue supporting legacy idle-memory clients
- **WHEN** a client reads the existing idle-memory policy or saves only the existing idle-memory field without a version
- **THEN** the legacy fields and semantics are preserved, and the operation leaves the SSH override unchanged

### Requirement: Local removal of a managed SSH source
The removal confirmation for a managed SSH source SHALL state that the target keeps the Wattline public key. Removal SHALL use the existing local removal behavior and SHALL NOT connect to the remote target, remove its public key or automatically modify local managed host trust.

#### Scenario: Remove and re-enroll a managed source
- **WHEN** a managed source is removed and later enrolled again without an identity change
- **THEN** only its local monitoring and data were removed, and the enrollment can reuse the same authorized public key and trusted host key

### Requirement: Optional registered machine description

Machine registration and configuration SHALL allow an optional single-line machine description to serve as a fallback when the sampled system model is unavailable. Existing registrations SHALL work without it.

#### Scenario: No readable model
- **WHEN** the device has a saved description but no readable model
- **THEN** the detail shows that description as registered information without requesting administrative access
