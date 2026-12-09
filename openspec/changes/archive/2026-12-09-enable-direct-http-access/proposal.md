# Proposal

## Why

AN-370 and AN-373 confirm that an operator who can reach the Wattline port should be able to use the workbench directly. The current listener and local Host check require an intermediary for access from another machine.

## What Changes

- **BREAKING default exposure:** ordinary Wattline listens on `0.0.0.0` and serves HTTP read/write on a reachable host IP and port without nginx, Tailscale Serve, a certificate, or new login requirements.
- Add `bind_host` for an explicit IP or loopback. Accept direct IP-literal authorities and localhost, reject arbitrary DNS Host values and cross-origin writes, and ignore forwarding metadata in HTTP mode.
- Retain optional Basic authentication and explicit private HTTPS with its loopback listener, exact authority, proxy marker, Funnel denial, write Origin check, and Secure archive session.
- Keep archive workspaces separate by browser session on ordinary HTTP. Document what a cookie on unencrypted HTTP can and cannot protect.
- Teach the Compose health probe to follow the effective listener and configured access mode. No deployed instance, proxy, node, or network changes are in scope.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `server-access`: direct HTTP listener and request policy, Compose startup and health, and temporary workspace isolation across access modes.

## Impact

Startup JSON gains an optional bind setting and its omission changes reachability in ordinary mode. Upgrading an ordinary installation that relied on implicit loopback requires setting `bind_host` to `127.0.0.1` before restart to keep that boundary. Existing private HTTPS and authentication settings continue to work and persistent formats do not change. Verify a non-loopback HTTP read and persisted synthetic write, cross-origin and wrong-Host denial, loopback and private HTTPS reachability boundaries, Basic authentication, separate browser archive sessions, and mode-aware health using temporary fixtures.
