# Design

## Context

`Monitor.run` owns the task and schedule for a single node. The collector already uses strict known-host verification with noninteractive public-key authentication and validates the machine ID and boot evidence in each response. Pinned samples additionally need the real handshake fingerprint. See [the proposal](proposal.md).

## Goals / Non-Goals

Keep sampler cadence, per-probe deadlines, payloads, results, and history semantics. The instance-wide setting covers eligible file and UI/API registrations without a registry or settings migration. Server logging policy and deployment are outside this change.

## Decisions

- The sampler owns a private OpenSSH control directory for its own lifetime. A short random directory under `/tmp` has mode 0700 and accommodates the Unix socket limit on macOS and Linux. OpenSSH's `%C` also partitions sockets by effective destination, port and remote user. Enabling reuse never joins a socket supplied by user or system SSH configuration.
- Let OpenSSH opportunistically create or attach to its master. Every poll still starts a separate noninteractive remote probe with its own stdin and output. One deadline bounds reading the output and waiting for the client. If a process keeps an inherited output pipe open, the deadline still triggers cleanup. OpenSSH can connect independently when its control socket is unusable. An explicit opt-out or a failure to prepare the private directory uses verified SSH with multiplexing disabled. [OpenSSH client configuration](https://man.openbsd.org/ssh_config#ControlMaster)
- Leave registration and pinned and Windows collection on their existing handshake paths. A sampler restarts when the registry starts pinning its identity. Reused connections inherit the original handshake trust, so close the private masters before the next poll at a five-minute renewal boundary. The OpenSSH master also expires after 30 seconds idle.
- A failed or interrupted poll retires private masters. The next scheduled poll can reauthenticate without a Wattline retry in the failed slot. A sampler exit closes its masters using the private local sockets and removes its directory. OpenSSH's idle timeout covers unexpected application termination.

## Risks / Trade-offs

- A transport may break during a probe. That sample can be offline, and success on the following slot requires strict SSH verification and fresh probe data.
- In-place trust or credential changes can take until the next handshake to affect existing connections. The five-minute renewal bounds reuse during continuous sampling. Restarting the service through its normal lifecycle closes owned masters sooner.
- The server can still emit one session-open and session-close record per probe. Transport-level records reflect connections, renewals and reconnects.

## Migration Plan

Existing installations default to reuse without a configuration or database migration. Operators can set top-level `"ssh_poll_reuse": false` and restart Wattline to use separate connections. Remove the setting before running an older Wattline binary.
