# resource-groups Specification

## Purpose

Organize computing and storage resources by physical room and logical cluster.

## Requirements

### Requirement: Room and cluster memberships

A resource SHALL have at most one room and SHALL be eligible for multiple clusters. Rooms SHALL support one optional owner and a location. Clusters SHALL support one directory user, Shared or unset. Operators SHALL be able to create, edit and delete these groups.

#### Scenario: Remove a populated group
- **WHEN** an operator confirms deletion after reviewing the affected resources
- **THEN** only the group and its links are removed, devices and history remain, and directory references prevent deletion while in use.

### Requirement: Cross-group navigation

A room SHALL list all its resources and their intersecting clusters. A cluster SHALL list all members across rooms and show how many are in each room or have no room.

#### Scenario: Open a cross-room cluster
- **WHEN** an operator follows a cluster from one room
- **THEN** the cluster shows all members and links back to each associated room, and device links lead to canonical detail.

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

### Requirement: Preview group membership before deletion

Existing group deletion SHALL keep its real `#group-dialog` member preview (`#group-delete-preview` listing affected devices and unlinking notice), default-focused cancel button, and explicit `confirm: true` confirmation from both detail and Resource Management views.

#### Scenario: Delete a populated group from either entry
- **WHEN** an operator initiates deletion from group detail or Resource Management
- **THEN** the affected members and unlinking notice are shown, and nothing is unlinked without confirmation

### Requirement: One resource management entry

Global navigation SHALL expose a single unified Resource Management entry (`#manage`) with type switching across rooms, logical clusters, and machines, without a people tab, and the machines type tab SHALL reuse the repository's real `#machine-dialog` registration and configuration flow (without treating prototype DOM IDs as contracts).

#### Scenario: Add a machine from Resource Management
- **WHEN** the operator chooses to add a machine in the machines type view
- **THEN** the existing machine registration dialog opens

### Requirement: Machine membership projection

Group views SHALL list a machine once when any of its sources belongs to the group. Cluster memberships SHALL include source memberships and a machine SHALL have one displayed room. Existing source placement SHALL remain accessible.

#### Scenario: Several sources share the same cluster
- **WHEN** two linked sources are assigned to a cluster or conflicting rooms and an operator clears the machine's room or removes the cluster link
- **THEN** the cluster lists and counts one machine, all verified linked sources update atomically in the same transaction, the cleared room or removed cluster stays cleared after refresh, and detail links resolve to the machine

### Requirement: Synchronize changes across the canonical machine sources

When a room assignment is updated or cleared or a cluster link is removed on a merged canonical machine via either the allocation canvas or traditional forms, Wattline SHALL synchronize all verified linked sources of that machine within the same transaction so cleared rooms or removed clusters do not reappear on refresh.

#### Scenario: Clear the canonical room or remove a cluster link
- **WHEN** the operator confirms the change in the canvas or the existing form
- **THEN** the change applies to all verified linked sources in one transaction and survives refresh

### Requirement: Compact room detail metrics

Room detail metric labels and values SHALL be more compact than the corresponding overview tiles and retain all readings without clipping at narrow widths.

#### Scenario: Long capacity reading
- **WHEN** the room detail has a long memory-capacity value
- **THEN** the value fits or wraps at the reduced type scale without causing horizontal document scrolling
