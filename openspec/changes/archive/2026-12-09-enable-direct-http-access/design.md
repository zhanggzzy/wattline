# Design

## Context

The CLI hard-codes its Uvicorn bind, ordinary FastAPI mode allows only two loopback Host names, and the Compose probe hard-codes its socket. Archive status and series currently use a shared workspace in ordinary mode. The archive service already supports per-session lookups and workspace limits for private HTTPS.

## Goals / Non-Goals

- Use one effective bind decision for server startup and health. Leave the private HTTPS request validator intact.
- Enforce ordinary HTTP trust at the app boundary and reuse the existing archive ownership model in both modes.
- Do not add a proxy, TLS listener, credentials, network controls, persistent storage migration, or deploy anything.

## Decisions

1. **Separate bind address and permitted HTTP authorities.** Validate `bind_host` as an unscoped IP literal, including an explicit wildcard. Resolve omitted binds to IPv4 wildcard in ordinary mode and IPv4 loopback in private mode. Reject a non-loopback override in private mode rather than silently ignoring it. In ordinary HTTP, accept a single valid IP-literal Host (bracketed for IPv6) or `localhost` with an optional port. Do not infer DNS names from interfaces, match arbitrary domains, or require the Host IP to equal a socket IP behind routing or NAT. A browser retaining an unapproved DNS name in Host cannot use it to reach the workbench.
2. **Keep transport metadata untrusted in ordinary mode.** Uvicorn continues to disable proxy header handling. For unsafe methods compare any Origin with the ordinary HTTP origin derived from Host, and accept only `same-origin` when a Fetch Metadata site header is present. Reject duplicates instead of choosing a value. Existing write handlers still require JSON (including for headerless tools), so an ordinary cross-site HTML form cannot stand in for an API client and cross-origin JavaScript JSON needs an unsupported preflight. Keep private HTTPS on its existing stricter checks and Basic as an optional independent challenge.
3. **Use separate cookies with the same workspace model.** Ordinary mode uses a distinct, host-only session cookie with Path=/, HttpOnly and SameSite=Strict, without Secure because ordinary non-loopback HTTP browsers cannot store it there. HTTPS keeps the existing Secure `__Host-` cookie. Both modes feed the mode-selected session token into start, status and series instead of using the service's shared fallback. Reuse the existing bounds (two workspaces per browser session, eight per process). To let HTTP users continue browsing successive machines at capacity, reclaim only the least recently used idle workspace from the requesting session, if any. Preparing jobs and workspaces with an in-flight chart read are not eligible. Keep HTTPS limits and rejection behavior unchanged. Cookie loss never selects another browser's workspace.
4. **Check HTTP health through the real app.** When bound to a wildcard, select the matching loopback address for dialing. Otherwise use the configured IP. Use the correct private HTTPS Host and marker only in private mode. In Basic mode expect a Basic challenge without reading or transmitting any password from the probe.

## Risks / Trade-offs

- Wider ordinary defaults → clearly document where ports become reachable and how to preserve loopback before an upgrade. Route, ACL and firewall rules determine who can connect. Host and Origin checks are browser protections, not authentication.
- Ordinary HTTP exposes traffic, including Basic credentials and archive session cookies, to the network path → document how to select private HTTPS where transport protection matters. Different browser sessions are isolated, not authenticated or isolated from someone who has the session token.
- The browser must retain session cookies for archive polling → blocked or cleared cookies do not recover an existing temporary job. Do not fall back to a shared job.
- Docker host networking on a VM targets the Linux Engine's host network → record the exact tested network vantage point. No live Tailnet or real-node validation is needed.

## Migration Plan

Ordinary installations that need their existing loopback boundary must set `bind_host` to `127.0.0.1` before their separately authorized restart. Private mode needs no configuration change. No schema or persistent history changes are part of this work. An older binary does not accept `bind_host`, so use the previous startup configuration if rolling back; temporary analysis jobs can be restarted.
