# Usage schedule Specification

## Purpose

Provides a timetable-like schedule showing which people were assigned to each machine over time alongside independent observed anomaly intervals, without mixing in personal wattage or utilization statistics.

## ADDED Requirements

### Requirement: Timetable view of machine assignments and independent anomalies

Wattline SHALL provide a `#schedule` timetable view displaying machines, time columns in `archive_timezone`, multi-person parallel assignment blocks, legacy `Shared` blocks, unassigned gaps, and an independent observed anomaly track sourced from persisted alert and observation records. It SHALL omit personal wattage, CPU/GPU utilization panels, and cold-archive decompression, and SHALL link each machine directly to its existing detail view and line charts.

#### Scenario: Offline machine with multiple parallel assignees
- **WHEN** a machine with two parallel assignees experiences a collection failure interval
- **THEN** the timetable renders the fault interval on the independent top anomaly track while keeping both assignee blocks intact below, without clearing assignees or attributing hardware usage to individuals

#### Scenario: Window before assignment tracking began
- **WHEN** an operator views a window partially or entirely earlier than `tracking_enabled_at`
- **THEN** pre-tracking intervals are clearly marked as untracked, baseline live records indicate unknown start (`start_known=0`), and windows wholly before `tracking_enabled_at` display zero fabricated spans

#### Scenario: Rename and delete an unused person
- **WHEN** a person is renamed and later removed after all current links are cleared
- **THEN** historical timetable blocks reflect the latest name snapshot with a removed-from-directory suffix without breaking continuity
