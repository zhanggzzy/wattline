# Private team deployment

This optional HTTPS mode is separate from [ordinary direct HTTP](../README.md#direct-http-access),
which defaults to all IPv4 interfaces and supports optional Basic
authentication. For private HTTPS, run one Wattline process on a trusted host
with a local persistent data directory. Put private
[Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) on the
same host in front of the loopback listener. Do not expose the backend port
through a container port publication, external proxy, or Tailscale Funnel.

Use the [server example](examples/config.server.example.json) and optionally
the [systemd example](examples/wattline.service) for a native installation,
or use the [Docker Compose installation](../README.md#deploy-with-docker-compose)
on a host that supports host networking. Set `server.host` to the exact
Serve HTTPS hostname and use Tailnet policy to grant the team access.
Private mode always binds to `127.0.0.1`. Omit `bind_host` or set it to that
address. Do not combine this mode with `viewer_password_file`. Everyone
admitted can read and change workbench settings, including SSH destinations.
There are no additional Wattline accounts or roles. The backend verifies the
loopback peer, exact authority, Serve HTTPS marker, and exact Origin on writes.
Local host processes are trusted and the listener cannot distinguish them from
Serve. Use a dedicated service account and SSH trust and credentials scoped to
monitoring. Deployment must confirm two admitted devices, a denied device,
and that port 8090 remains loopback-only.

Each browser's temporary archive workspace is isolated by an HTTPS-only,
HTTP-only session cookie. Existing registry, SSH trust, hot and warm samples,
and indexed cold archives keep their identities. Before upgrade, stop the old
service and copy the entire data directory, including cold files and any WAL.
Restore that complete copy and the old configuration to roll back. A retired
AN-310 candidate database is rejected. Restore from a published v13 backup
instead of opening or altering it with this candidate.

## Optional SSH reference events

`ssh_login_feeds` maps Linux host endpoint IDs to normalized UTF-8 JSON files.
Relative paths resolve from the startup JSON. Use a protected directory and an
owner-only regular file, replaced atomically by an authorized exporter. The
maximum is 8 KiB and 24 events. Use the verified host and boot identifiers and
UTC epoch millisecond times. Wattline never reads raw auth logs, infers active
sessions, identifies a person from an account, or exports these events to chat.

~~~json
{"host_id":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","boot_id":"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa","at":1790000001000,"events":[{"account":"fixture","kind":"login","at":1790000000000}]}
~~~

The optional `ssh_login_window_seconds` defaults to 900 (60–3600). Unreadable,
mismatched, and stale feeds display as unavailable. An empty import shows that
no recent events were received.
