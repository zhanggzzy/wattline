# Design

## Context

The native launcher uses one Uvicorn worker and binds `127.0.0.1` with proxy-header rewriting disabled. Its private HTTPS mode trusts the local peer, verifies the exact authority and HTTPS marker, rejects Funnel, and checks write origins. Storage uses SQLite WAL and cold files under `data_dir`, with a single-writer lock.

## Goals / Non-Goals

- Use the same launcher, proxy boundary, and storage format as a native deployment.
- Keep configuration, credentials, and data outside the image and provide a blank start without external services.
- Do not add ingress, deploy anyone's instance, migrate a custom Compose project automatically, or support multi-replica storage.

## Decisions

1. Use Linux host networking and no published ports. A bridge with port mapping cannot reach a container-loopback listener without a forwarding layer or a broader bind. On native Linux, same-host Serve can continue to use `http://127.0.0.1:<port>`. Docker Desktop host networking is conditional, and for a Linux VM the relevant loopback belongs to that VM unless the runtime forwards it.
2. Use a non-root application image with Python, OpenSSH, IANA timezone data and CA certificates. Allowlist the package sources and needed build files in the Docker build context. Feishu dependencies are an opt-in build argument, not runtime credentials. Limit Linux capabilities and disallow privilege escalation. Use a loopback health check aware of the startup JSON so it works with a custom port and existing access modes without adding an unauthenticated API route.
3. Use bind-mounted directories with an explicit numeric owner. Keep config read-only and mount all of `data_dir` read-write so SQLite sidecars and cold files live together. Directory mounts also let ordinary atomic config-file replacement take effect when the service restarts. An explicit Compose override adds only the service's dedicated read-only SSH directory at the OpenSSH home path. Do not use personal SSH directories or an agent socket.

## Risks / Trade-offs

- Host networking makes host-local services reachable to the container and the backend reachable to other host-local processes. Run on a trusted host and verify that the port is free and stays loopback-only. An engine offering only a bridge does not meet the required deployment boundary.
- Fixed UID/GID makes OpenSSH and bind-mount permissions predictable on native Linux. The Engine must see appropriate ownership and permissions, not just the CLI host. VM file sharing and rootless/remapped configurations are not assumed equivalent to native Linux.
- Bind mounts make backups straightforward, but mistakes can open an empty store or start a different project. Require existing paths, keep startup config and data together in a complete backup, and document reusing the same Compose project/files and mounts.

## Migration Plan

Start with the empty JSON and an empty data directory. For an upgrade, stop the only writer and snapshot the full state and configuration before building or starting the candidate. Keep the old image/Compose revision. If rollback is needed, move upgraded state aside and restore the pre-upgrade snapshot before restarting the old release. Private credentials are managed separately and are never stored in Git or image layers.
