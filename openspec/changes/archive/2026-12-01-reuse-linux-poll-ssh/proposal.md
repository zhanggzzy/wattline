# Proposal

## Why

AN-258 addresses the repeated Linux sshd disconnect records observed in AN-256. Wattline opens a new transport for every scheduled probe, so a healthy endpoint on a ten-second interval generates six SSH disconnects per minute.

## What Changes

- Reuse a transport by default for scheduled Linux SSH probes without a Wattline fingerprint pin, including installations whose configuration predates the option. Keep each probe and its current schedule, timeout, and identity checks.
- Use node- and instance-private sockets. Bound idle retention and renew active transports periodically so new handshakes repeat SSH trust checks.
- Allow an instance-wide opt-out in the configuration file. Retain the existing enrollment, identity, pinned-host, Windows, and local collection paths.
- Verify three consecutive complete samples on one real SSH transport with an older configuration, independent connections with explicit opt-out, recovery after a broken transport, and cleanup when a sampler stops.

## Capabilities

### New Capabilities

### Modified Capabilities

- `machine-registry` gains a file-configured SSH polling policy for eligible registered machines.

## Impact

This affects machine configuration, the scheduled collector, sampler lifecycle, and operator documentation. It adds no external runtime dependency or data migration. Reuse reduces transport-level authentication and disconnect records. Server-side session records remain governed by the server's logging policy.
