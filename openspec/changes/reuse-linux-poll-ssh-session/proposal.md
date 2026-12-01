# Proposal

## Why

AN-266 follows up on AN-256. Wattline reuses the authenticated SSH transport for eligible Linux nodes, but OpenSSH still starts and closes a remote session at every sample. At a ten-second interval that can produce six session openings and closings per minute.

## What Changes

- Reuse one verified SSH connection and remote session across eligible scheduled samples, with full checks and fresh machine and boot evidence on each sample.
- Bound the exchange and session lifetime. Retire failed sessions and recover on a scheduled poll. Close active sessions on disable, removal, or shutdown.
- Verify authentication, TCP connection, and remote session counts independently under isolated OpenSSH at ten-second intervals. Verify independent sessions with reuse disabled.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `machine-registry` extends the existing Linux polling reuse policy to cover the remote SSH session.

## Impact

The Linux SSH collector, probe, scheduler cleanup and reuse documentation change. The existing website, JSON, default precedence and enrollment, pinned, Windows and local collection paths keep their current behavior. No target installation or data migration is required. Implementation and verification use a task checkout and isolated test environment.
