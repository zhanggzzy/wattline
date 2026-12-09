# Spec Delta

## ADDED Requirements

### Requirement: Host-first machine identity and resource metadata

Machine details SHALL lead with the sampled hostname when available, followed by the monitored address and model or registered description. Resource type, specification, assignments and committed task labels SHALL be presented as readable chips without requiring SSH usernames.

#### Scenario: Missing or mixed hardware specifications
- **WHEN** a machine has unavailable specifications or different GPU models
- **THEN** verified logical cores and CPU architecture remain distinct, observed GPU models are individually identified, and quantities or total VRAM are not presented as complete unless verified

### Requirement: Categorized machine resource cards

Machine details SHALL keep CPU, memory and storage in distinct live resource cards and include a GPU card for GPU resources with utilization, specifications and driver. Unknown observations SHALL remain distinct from zero. The SSH login log SHALL NOT be shown in machine details.

#### Scenario: Machine with SSH login evidence
- **WHEN** existing login evidence is returned by the API
- **THEN** the machine page does not render the login log, GPU and process inspection remain available, and existing SSH functionality is unaffected
