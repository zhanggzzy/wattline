# Spec Delta

## MODIFIED Requirements

### Requirement: One resource management entry

Global navigation SHALL expose a single unified Resource Management entry (`#manage`) with type switching across rooms, logical clusters, and machines, without a people tab, and the machines type tab SHALL reuse the repository's real `#machine-dialog` registration and configuration flow (without treating prototype DOM IDs as contracts).

#### Scenario: Add a machine from Resource Management
- **WHEN** the operator chooses to add a machine in the machines type view
- **THEN** the existing machine registration dialog opens

## ADDED Requirements

### Requirement: Compact room detail metrics

Room detail metric labels and values SHALL be more compact than the corresponding overview tiles and retain all readings without clipping at narrow widths.

#### Scenario: Long capacity reading
- **WHEN** the room detail has a long memory-capacity value
- **THEN** the value fits or wraps at the reduced type scale without causing horizontal document scrolling
