# Spec Delta

## ADDED Requirements

### Requirement: Managed SSH state alongside optional external credentials
The provided Compose deployment SHALL keep instance-managed SSH keys and verified host trust within the persistent data directory. It SHALL support managed enrollment without an external SSH mount and alongside the optional read-only mount, without changing the loopback or private HTTPS access boundary.

#### Scenario: Recreate a Compose instance with the same data mount
- **WHEN** the service container is replaced while preserving the data directory
- **THEN** the same instance key and managed host trust remain available, and existing external settings still use their own credentials
