# product-version Specification

## Purpose

Identify the running Wattline product consistently and distinguish feature batches from fixes for operators and maintainers.

## Requirements

### Requirement: One three-segment product version

Wattline SHALL share a single numeric major.minor.patch version across the installed package, service and workbench. The project SHALL advance major for large features or refactors, minor for functional additions, and patch for bugfix-only changes, resetting lower segments when a higher one increases.

#### Scenario: A compatible feature batch is prepared
- **WHEN** a compatible feature batch advances minor
- **THEN** patch resets to zero and the installed workbench and package report the same version
