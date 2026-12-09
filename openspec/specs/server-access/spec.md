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

The repository SHALL provide a single-instance Compose deployment that starts with no SSH nodes or external credentials. It SHALL use the Docker host network without publishing a container port, preserve the selected mode's listener and access checks, and probe the existing HTTP route in that mode.

#### Scenario: Empty install on a supported Docker host
- **WHEN** an operator starts the provided Compose project using the empty example on a supported Docker host
- **THEN** the workbench is healthy on its configured port and reachable by clients with a route to the Docker host IPv4 address and firewall permission, without SSH or notification setup

#### Scenario: Explicit bind or Basic configuration
- **WHEN** the operator configures an explicit listener or optional Basic authentication
- **THEN** the health probe follows the effective address and port and checks the normal response or the expected Basic challenge

#### Scenario: Optional private HTTPS entry
- **WHEN** the operator configures the exact Serve hostname and puts a same-host private Tailscale Serve endpoint in front of the Compose backend
- **THEN** the backend remains bound to IPv4 loopback, the existing loopback peer, Host, HTTPS marker, Funnel and write Origin checks still apply without an alternate direct backend entry, and the probe verifies the protected route from loopback

### Requirement: Persistent Compose state and external credentials

The Compose deployment SHALL keep the entire data directory outside the container lifecycle and support OpenSSH with a deployment-specific directory mounted read-only. Configuration, data and credentials SHALL remain outside the image.

#### Scenario: Container replaced or deployment rolled back
- **WHEN** the operator replaces the container using the same data directory or restores the complete stopped-service backup with the previous version
- **THEN** the deployment uses the corresponding retained registry and SQLite state, including any WAL, and cold archive files rather than creating a fresh data set

#### Scenario: Optional SSH directory
- **WHEN** the operator supplies dedicated trust, configuration and keys through the SSH override
- **THEN** the non-root service can resolve configured OpenSSH aliases and use the mounted files without modifying them or accessing the operator's home directory

### Requirement: Managed SSH state alongside optional external credentials

The provided Compose deployment SHALL keep instance-managed SSH keys and verified host trust within the persistent data directory. It SHALL support managed enrollment without an external SSH mount and alongside the optional read-only mount, without changing the configured listener or private HTTPS access boundary.

#### Scenario: Recreate a Compose instance with the same data mount
- **WHEN** the service container is replaced while preserving the data directory
- **THEN** the same instance key and managed host trust remain available, and existing external settings still use their own credentials

### Requirement: Direct HTTP workbench access

Without explicit private HTTPS mode, Wattline SHALL serve the workbench and its APIs directly over HTTP, bind to `0.0.0.0` by default, and support an explicit IP bind including loopback. Access SHALL require no application credentials unless Basic authentication is configured.

#### Scenario: Reach an ordinary deployment by its IP
- **WHEN** a client can reach the port on a non-loopback IPv4 address of a default ordinary deployment
- **THEN** the client can load the workbench and persist a same-origin update without any proxy, HTTPS, or additional login

#### Scenario: Limit ordinary listening
- **WHEN** an operator explicitly sets `bind_host` to a local IP address
- **THEN** the backend listens only on that address and the workbench remains available there using the configured port

#### Scenario: Preserve optional Basic authentication
- **WHEN** ordinary mode has a configured Basic password
- **THEN** the workbench and its APIs reject missing or invalid credentials and still enforce the same Host and write-origin policy with valid credentials

### Requirement: Ordinary HTTP request boundary

Wattline SHALL accept valid IP-literal Host authorities and localhost in ordinary mode, reject missing, ambiguous or unapproved Host authorities, and reject cross-origin browser writes. Forwarded Host, scheme, and client information SHALL NOT authorize an ordinary HTTP request.

#### Scenario: Unapproved DNS authority
- **WHEN** a request reaches Wattline with an arbitrary DNS name as its Host, even if DNS resolves to the listening IP or a forwarding header supplies a valid IP
- **THEN** the request receives HTTP 400 without reaching the workbench or API handler

#### Scenario: Direct writes do not trust forwarding headers
- **WHEN** a write supplies a mismatched Origin or non-same-origin browser fetch metadata, even if a proxy header matches that origin
- **THEN** it receives HTTP 403 and leaves stored state unchanged

#### Scenario: Local non-browser tools still work
- **WHEN** a direct client sends valid JSON without browser Origin or fetch metadata to an accepted Host
- **THEN** those absent headers alone do not prevent the write

### Requirement: Separate archive browser workspaces

Wattline SHALL isolate temporary archive analysis jobs and their chart results by browser session in both access modes. Ordinary HTTP SHALL use a host-only HttpOnly session cookie usable on a non-loopback HTTP origin. Private HTTPS SHALL retain its existing Secure `__Host-` cookie.

#### Scenario: One browser opens an archive analysis
- **WHEN** a browser starts an analysis and another browser with no corresponding session cookie checks the same machine
- **THEN** only the first browser can see that job and its chart results, and a new analysis started in the second browser has a separate workspace

#### Scenario: Continue browsing different machines over HTTP
- **WHEN** an ordinary HTTP session requests a new workspace at capacity and has an idle workspace of its own
- **THEN** the server can reclaim the oldest idle workspace of that session to start the new job without evicting ongoing work or another session's workspace
