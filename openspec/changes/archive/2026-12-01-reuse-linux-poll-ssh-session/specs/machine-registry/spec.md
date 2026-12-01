# Spec Delta

## MODIFIED Requirements

### Requirement: Configurable SSH transport reuse for scheduled Linux sampling

Scheduled Linux SSH samples without a Wattline host-key pin SHALL attempt connection and remote session reuse by default. Each new transport SHALL require a trusted SSH host key and public-key login. Each poll SHALL run the configured checks and validate the expected machine identity and boot evidence. Enrollment, identity checks, pinned or Windows sampling, and local sampling SHALL retain their established behavior.

#### Scenario: Consecutive samples on an eligible host
- **WHEN** the effective SSH polling reuse policy is enabled and the authenticated connection and remote session remain usable across scheduled samples of an eligible machine
- **THEN** the polls share that SSH connection and remote session and produce independently validated readings on the existing schedule
- **AND** each sampler exchanges one bounded request and response at a time, under the existing collection deadline and concurrency limit

#### Scenario: Disable reuse explicitly
- **WHEN** the effective SSH polling reuse policy is disabled
- **THEN** scheduled probes use a new SSH connection and remote session per sample with strict host-key verification and public-key login, regardless of other OpenSSH control socket settings

#### Scenario: Reconnect without trusting a replacement key
- **WHEN** a reused connection breaks and a subsequent scheduled poll needs a new connection
- **THEN** the poll can recover at its scheduled time if verification succeeds, rejects an untrusted replacement host key, and verifies fresh machine and boot evidence

#### Scenario: A poll fails mid-session
- **WHEN** the connection fails during an exchange, the probe times out, the exchange is malformed, or the collected identity cannot be verified
- **THEN** Wattline records a failed sample and retires the session without probing again in that scheduled slot
- **AND** subsequent scheduled samples can start a fresh verified session

#### Scenario: Private transport expires or stops
- **WHEN** a connection idles, reaches its renewal age, or reuse stops due to a policy change, disablement, removal, or service shutdown
- **THEN** Wattline bounds idle lifetime and future reuse, owns the connection and session exclusively for the sampler, and closes the applicable local and remote resources
- **AND** scheduled sampling never joins an external OpenSSH master

#### Scenario: A private control socket is unavailable
- **WHEN** the client cannot create or use a control socket
- **THEN** verified scheduled SSH sampling can proceed because it uses a direct session without a control socket
