# Spec Delta

## ADDED Requirements

### Requirement: Configurable SSH transport reuse for scheduled Linux sampling

Scheduled Linux SSH samples without a Wattline host-key pin SHALL attempt transport reuse by default. Each new transport SHALL require a trusted SSH host key and public-key login. Each poll SHALL run the configured checks and validate the expected machine identity and boot evidence. Enrollment, identity checks, pinned or Windows sampling, and local sampling SHALL retain their established behavior.

#### Scenario: Consecutive samples on an eligible host
- **WHEN** `ssh_poll_reuse` is true or omitted from the instance configuration, and a trusted transport remains usable across scheduled samples of an eligible machine
- **THEN** the polls use the same SSH connection and produce independently validated readings on the existing schedule

#### Scenario: Disable reuse explicitly
- **WHEN** the instance configuration sets `ssh_poll_reuse` to false
- **THEN** scheduled probes use a new SSH connection per sample with strict host-key verification and public-key login, regardless of other OpenSSH control socket settings

#### Scenario: Reconnect without trusting a replacement key
- **WHEN** a reused connection breaks and a subsequent poll needs a new connection
- **THEN** the poll can recover at its scheduled time if verification succeeds, and rejects an untrusted replacement host key

#### Scenario: Private transport expires or stops
- **WHEN** a connection idles, reaches its renewal age, or its sampler is stopped due to disabling a machine, removing it, or shutting down Wattline
- **THEN** Wattline bounds idle lifetime and future reuse, keeps its control sockets private to the sampler and SSH destination, and closes owned masters on sampler stop

#### Scenario: A private control socket is unavailable
- **WHEN** Wattline cannot create or use its private control socket
- **THEN** scheduled samples can use ordinary verified SSH without joining an external master
