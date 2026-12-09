# server-access Specification

## Purpose

Defines single-instance private Tailnet server operation with same-privilege operator access, strict origin protection, and fail-fast schema migration integrity checks.

## Requirements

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

### Requirement: Single-instance Docker Compose deployment

The repository SHALL provide a single-instance Compose deployment that starts with no SSH nodes or external credentials. It SHALL keep the backend reachable only over loopback on the Docker host, without publishing a container port or weakening the private server access checks.

#### Scenario: Empty install on a supported Docker host
- **WHEN** an operator starts the provided Compose project using the empty example on a supported Docker host
- **THEN** the workbench is available on the Docker host's loopback, no non-loopback address serves the backend port, and no SSH or notification setup is required

#### Scenario: Optional private HTTPS entry
- **WHEN** the operator configures the exact Serve hostname and puts a same-host private Tailscale Serve endpoint in front of the Compose backend
- **THEN** the existing loopback peer, Host, HTTPS marker, Funnel and write Origin checks still apply without an alternate direct backend entry

### Requirement: Persistent Compose state and external credentials

The Compose deployment SHALL keep the entire data directory outside the container lifecycle and support OpenSSH with a deployment-specific directory mounted read-only. Configuration, data and credentials SHALL remain outside the image.

#### Scenario: Container replaced or deployment rolled back
- **WHEN** the operator replaces the container using the same data directory or restores the complete stopped-service backup with the previous version
- **THEN** the deployment uses the corresponding retained registry and SQLite state, including any WAL, and cold archive files rather than creating a fresh data set

#### Scenario: Optional SSH directory
- **WHEN** the operator supplies dedicated trust, configuration and keys through the SSH override
- **THEN** the non-root service can resolve configured OpenSSH aliases and use the mounted files without modifying them or accessing the operator's home directory

### Requirement: Managed SSH state alongside optional external credentials
The provided Compose deployment SHALL keep instance-managed SSH keys and verified host trust within the persistent data directory. It SHALL support managed enrollment without an external SSH mount and alongside the optional read-only mount, without changing the loopback or private HTTPS access boundary.

#### Scenario: Recreate a Compose instance with the same data mount
- **WHEN** the service container is replaced while preserving the data directory
- **THEN** the same instance key and managed host trust remain available, and existing external settings still use their own credentials
