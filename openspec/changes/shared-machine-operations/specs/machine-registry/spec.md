# machine-registry Delta Specification

## MODIFIED Requirements

### Requirement: Optional assigned user per machine

A registered machine SHALL support zero or more distinct people from the shared directory for both new and existing resources. Its detail view SHALL expose the assignee editor in the real Configure dialog (`#machine-dialog` -> `#machine-assignment-section` -> `#assignee-dialog`) regardless of collection status, keeping general settings saves isolated from separately edited assignees and keeping node removal behind `#remove-dialog` confirmation. The real `#assignee-dialog` and create-mode `#registration-user` inside `#machine-dialog` SHALL use native checkbox chips (`0..N`, removing `<select id="assignee-mode">`, `<option value="legacy">`, and `<select name="resource_user">`), report the current selection count, and support searching, editing, saving (including `0` people), cancelling, clearing, draft preservation on error or timeout, and directory maintenance with `>= 44x44 CSS px` narrow-screen touch targets.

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

### Requirement: Shared resource assignment

The dashboard SHALL allow zero or more distinct directory people for new and existing resource assignments without introducing a separate registration status badge or legacy UI gate. Existing `Shared` records SHALL stay visible and survive unrelated updates until explicitly replaced or cleared. Registration and assignee APIs SHALL accept `person_ids`, relax `mode="person"` to accept one or more IDs, remain compatible with legacy `person_id` / `shared` payloads (rejecting mutually exclusive combinations with HTTP 422), and retain read-only derived `assignment_mode="legacy"` when more than one person is assigned.

#### Scenario: Switch a legacy assignment explicitly
- **WHEN** an operator replaces or clears a previously `Shared` resource or saves multiple assignees via `person_ids`
- **THEN** the stored assignment updates atomically, unrelated edits preserve legacy `Shared`, and API responses retain read-only `assignment_mode="legacy"` for two or more people without restricting UI editing
