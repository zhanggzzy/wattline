# Machine usage Specification

## Purpose

Keeps advisory operator assignments visually and semantically separate from collected hardware status and optional SSH session records.

## ADDED Requirements

### Requirement: Declared use derives solely from the assignee set

The dashboard SHALL render `0..N` assigned people directly without adding a separate registration status column or badge, SHALL display neutral non-green styling for idle per-GPU workload observations, and SHALL never infer or modify assignees from GPU activity or offline monitoring states.

#### Scenario: Busy GPU with no assignees and offline machine with multiple assignees
- **WHEN** one machine reports active GPU utilization with no assignees and another machine goes offline while assigned to two people
- **THEN** the first machine stays unassigned without implying hardware availability, its idle GPU card uses neutral non-green styling, and the offline machine retains both assignees

### Requirement: Optional minimal SSH session history

When `ssh_login_feeds` is explicitly configured, Wattline SHALL load only validated normalized JSON event files with strict schema checks and regular-file permission checks, SHALL never read raw system auth logs, and SHALL display four distinct states (`disabled`, `observed`, `empty`, `unavailable`) without fabricating logout times.

#### Scenario: Login without logout and malformed feed
- **WHEN** one endpoint feed contains a login event without a logout event and another contains an unexpected `source_ip` field
- **THEN** the first renders the login time with an explicit no-logout note and the second falls back to `unavailable` without exposing raw fields
