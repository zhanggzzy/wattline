## MODIFIED Requirements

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
