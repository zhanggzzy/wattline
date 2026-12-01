## MODIFIED Requirements

### Requirement: Configurable SSH transport reuse for scheduled Linux sampling

Scheduled Linux SSH samples without a Wattline host-key pin SHALL attempt transport reuse by default. Each new transport SHALL require a trusted SSH host key and public-key login. Each poll SHALL run the configured checks and validate the expected machine identity and boot evidence. Enrollment, identity checks, pinned or Windows sampling, and local sampling SHALL retain their established behavior.

#### Scenario: Consecutive samples on an eligible host
- **WHEN** the effective SSH polling reuse policy is enabled and a trusted transport remains usable across scheduled samples of an eligible machine
- **THEN** the polls use the same SSH connection and produce independently validated readings on the existing schedule

#### Scenario: Disable reuse explicitly
- **WHEN** the effective SSH polling reuse policy is disabled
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

## ADDED Requirements

### Requirement: Global dashboard configuration for SSH polling reuse

Global configuration SHALL expose a localized choice to inherit from startup configuration, enable reuse or disable reuse. The dialog SHALL show the saved effective state and its source. A persisted website override SHALL take precedence over an explicit `ssh_poll_reuse` in the startup JSON, which SHALL take precedence over the built-in enabled default.

#### Scenario: Use the startup configuration
- **WHEN** an operator clears the override or opens the dialog after upgrading a database with no override
- **THEN** the effective state follows the JSON value, including an explicit false, or defaults to enabled when the file omits the setting

#### Scenario: Apply and persist a website override
- **WHEN** an operator saves a valid explicit override
- **THEN** the page and later service runs report the explicit setting, including false, and scheduled sampling uses the new policy without a service restart
- **AND** when the new policy disables reuse, Wattline retires its active reusable transports as part of the successful save while preserving full collection

#### Scenario: Cancel, fail or conflict
- **WHEN** an operator cancels, persistence fails, or a submitted page revision is stale
- **THEN** that edit leaves the saved and active policies intact, and a failed or stale save is indicated in the dialog

#### Scenario: Continue supporting legacy idle-memory clients
- **WHEN** a client reads the existing idle-memory policy or saves only the existing idle-memory field without a version
- **THEN** the legacy fields and semantics are preserved, and the operation leaves the SSH override unchanged
