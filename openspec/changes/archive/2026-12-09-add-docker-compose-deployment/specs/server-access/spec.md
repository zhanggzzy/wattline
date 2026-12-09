# Spec Delta

## ADDED Requirements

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
