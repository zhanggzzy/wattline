# Server access Specification

## Purpose

Defines single-instance private Tailnet server operation with same-privilege operator access, strict origin protection, and fail-fast schema migration integrity checks.

## ADDED Requirements

### Requirement: Private Tailnet server access without secondary accounts

When configured for private Tailnet server mode behind local HTTPS proxying, Wattline SHALL allow Tailnet-authorized operators equal read and write access without introducing application login accounts or role hierarchies, and SHALL reject cross-origin state-changing requests with HTTP 403.

#### Scenario: Two Tailnet operators edit independently
- **WHEN** two browser contexts access the service through the configured local HTTPS proxy without Wattline login credentials
- **THEN** both can inspect devices, edit `0..N` assignees, and manage resources while cross-origin write requests receive HTTP 403 and leave stored state unchanged

### Requirement: Schema origin guard and non-silent migration verification

On every startup, `prepare_schema` SHALL verify actual SQLite table invariants against `sqlite_master` even when `PRAGMA user_version` already equals `SCHEMA_VERSION`, SHALL never silently skip required table creation due to a colliding version number from a retired candidate lineage, and SHALL fail fast with a database error when retired candidate tables or missing required tables are detected.

#### Scenario: Colliding retired candidate database opened at startup
- **WHEN** a database created by the retired local candidate (`user_version` 14 or 15 containing `machine_claims` and lacking formal milestone tables) or a database missing a required table for its `user_version` is opened
- **THEN** startup raises an explicit database error instead of silently returning or skipping table creation, leaving stored data untouched for backup restoration
