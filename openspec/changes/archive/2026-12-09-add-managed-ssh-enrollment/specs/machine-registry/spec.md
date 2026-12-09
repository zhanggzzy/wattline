# Spec Delta

## ADDED Requirements

### Requirement: Local removal of a managed SSH source
The removal confirmation for a managed SSH source SHALL state that the target keeps the Wattline public key. Removal SHALL use the existing local removal behavior and SHALL NOT connect to the remote target, remove its public key or automatically modify local managed host trust.

#### Scenario: Remove and re-enroll a managed source
- **WHEN** a managed source is removed and later enrolled again without an identity change
- **THEN** only its local monitoring and data were removed, and the enrollment can reuse the same authorized public key and trusted host key
