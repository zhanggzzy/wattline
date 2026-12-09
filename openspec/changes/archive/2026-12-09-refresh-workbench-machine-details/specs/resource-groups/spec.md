# Spec Delta

## MODIFIED Requirements

### Requirement: One resource management entry

Global navigation SHALL expose a single unified Resource Management entry (`#manage`) with type switching across rooms, logical clusters, and machines, without a people tab, and the machines type tab SHALL reuse the repository's real `#machine-dialog` registration and configuration flow (without treating prototype DOM IDs as contracts).

#### Scenario: Add a machine from Resource Management
- **WHEN** the operator chooses to add a machine in the machines type view
- **THEN** the existing machine registration dialog opens

### Requirement: Unified configuration for rooms and clusters

Room and cluster details SHALL expose localized Configure controls for attributes, owner or user, cluster membership and the local Linux idle tolerance override. Their configuration SHALL show the level's value or inheritance state.

#### Scenario: View a room with inherited policy
- **WHEN** an operator views room configuration without a room override
- **THEN** the global effective value and its source are shown as the room baseline

#### Scenario: View a cluster spanning rooms
- **WHEN** an operator views cluster configuration with members in distinct rooms
- **THEN** each applicable member can show its own effective value and source, even if the cluster has no single inherited value

#### Scenario: Fail to save a group
- **WHEN** changing policy and group fields together fails
- **THEN** the saved policy, group attributes and membership all remain at their previous values

#### Scenario: Manage all four resource types from one entry and delete a group safely
- **WHEN** an operator opens Resource Management, switches among rooms, logical clusters, and machines, adds or edits a machine, and initiates room or cluster deletion
- **THEN** each type uses a consistent searchable list and creation flow, machine creation/editing reuses real `#machine-dialog` with `0..N` assignees (edit mode keeping general settings separate from `#assignee-dialog` and removal behind `#remove-dialog`), group deletion opens `#group-dialog` with `#group-delete-preview` and explicit confirmation before unlinking, and the separate People entry is not duplicated as a Resource Management tab

## ADDED Requirements

### Requirement: Compact room detail metrics

Room detail metric labels and values SHALL be more compact than the corresponding overview tiles and retain all readings without clipping at narrow widths.

#### Scenario: Long capacity reading
- **WHEN** the room detail has a long memory-capacity value
- **THEN** the value fits or wraps at the reduced type scale without causing horizontal document scrolling
