# resource-groups Delta Specification

## MODIFIED Requirements

### Requirement: Unified configuration for rooms and clusters

Room and cluster details SHALL expose localized Configure controls for attributes, owner or user, cluster membership and the local Linux idle tolerance override. Their configuration SHALL show the level's value or inheritance state. Existing group deletion SHALL keep its real `#group-dialog` member preview (`#group-delete-preview` listing affected devices and unlinking notice), default-focused cancel button, and explicit `confirm: true` confirmation from both detail and Resource Management views. Global navigation SHALL expose a single unified Resource Management entry (`#manage`) with type switching across rooms, logical clusters, machines, and people instead of duplicate global group and people tabs, and the machines type tab SHALL reuse the repository's real `#machine-dialog` registration and configuration flow (without treating prototype DOM IDs as contracts).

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
- **WHEN** an operator opens Resource Management, switches among rooms, logical clusters, machines, and people, adds or edits a machine, and initiates room or cluster deletion
- **THEN** each type uses a consistent searchable list and creation flow, machine creation/editing reuses real `#machine-dialog` with `0..N` assignees (edit mode keeping general settings separate from `#assignee-dialog` and removal behind `#remove-dialog`), group deletion opens `#group-dialog` with `#group-delete-preview` and explicit confirmation before unlinking, and no duplicate global people or group tabs appear
