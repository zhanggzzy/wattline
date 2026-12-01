# Design

## Context

The previous polling changes retain a per-sampler OpenSSH control master. The scheduler runs another SSH client and remote invocation for each poll. The existing global policy resolves a persisted website override, then the startup JSON value, then the built-in enabled default.

## Goals

Use the existing OpenSSH client, target Python interpreter, probe data, schedule and concurrency limit. Each sampler owns its connection and each request performs its usual machine and boot checks. Lifecycle actions share the sampler's existing serialization.

## Decisions

- Open one foreground non-PTY SSH subprocess to the bundled Python probe for an eligible sampler. The command contains only the probe source, its fixed session mode and a numeric watchdog limit. The remote process lives with the SSH channel and requires no installation. The subprocess exclusively owns the transport and remote session. Disable client multiplexing and forwarding on this path so it uses no control sockets, even when the operator's SSH configuration sets a control path. Keep strict OpenSSH known-host verification and public-key authentication. Registration, pinned Linux, Windows and local collection continue using their existing one-shot entry points. [OpenSSH client configuration](https://man.openbsd.org/ssh_config)
- Exchange newline-delimited JSON with sequence numbers over stdin and stdout. Use the same monitoring function and response/error payloads as the one-shot command. Cap a request at 64 KiB and a response at 1 MiB, including framing. Accept one response matching the current request, and stop reuse on an invalid frame or failed sample. Remote input only supplies probe options as data. Keep stderr out of the protocol and avoid retaining it for an unpinned reused session.
- Retain the existing 300-second renewal boundary because OpenSSH only checks its trust settings and credentials during a fresh handshake. Retire the connection before the first sample at or after that age so an in-progress sample can finish under its existing deadline. Retain 30 seconds of idle time. The remote loop bounds its idle read, and the client closes stdin on idle and uses encrypted server-alive messages to detect a dead peer. The remote watchdog also bounds each collection and output flush to the client's collection budget plus a small cleanup allowance. OpenSSH supplies the normal connect timeout.
- On normal retirement, close stdin so the remote loop exits on EOF and the SSH client can reap the result. Allow one second for local exit, then kill the local process group and reap the subprocess. An abrupt Wattline exit also closes its pipe. The remote watchdog bounds a worker whose channel or output stalls. If a disconnect is already known before a scheduled request starts, authenticate on that slot. If an exchange fails, clear the session and record the failure without issuing a second request in the same slot.

## Risks / Trade-offs

A sample spaced beyond the idle limit can start a new remote session. A busy connection can remain trusted beyond the renewal age while the current bounded request finishes. Hosts with command wrappers must pass through the existing probe command and preserve its stdin/stdout. These hosts can use independent connections via the existing switch if a wrapper is incompatible with the session protocol.

## Migration Plan

The upgrade uses the existing settings and leaves the database schema at the current version. An operator can switch to independent connections from the existing global configuration. Rolling back to the current main revision restores per-poll remote sessions with the same effective setting.
