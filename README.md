# Wattline

A standalone workbench for monitoring Linux and Windows machines and their NVIDIA GPUs over SSH. The web interface supports Simplified Chinese (default) and English, with a persistent language selector in the top bar. See [localization](docs/localization.md) for preferences, fallback rules and adding languages.

- The background sampler collects machine health, CPU and memory, GPU utilization, VRAM, temperature and power. The GPU process view shows the account, workload evidence, start time and elapsed runtime at sampling when available.
- Enroll machines from the overview, set per-machine checks and polling intervals, drag to reorder, and remove nodes with their monitoring data.
- Assign people from a shared directory. The machine list shows each machine's assignees as wrapping chips in a dedicated column beside Status, with a localized unassigned value and literal spacing; details repeat the names. When the list container is too narrow for all seven columns, the list becomes labelled cards instead of scrolling horizontally.
- The dashboard reads 24 hours of raw history. Machine and GPU details show up to 7 days. Older samples are kept in local gzip archives.
- Verified Linux endpoints that share the same kernel boot appear once as a machine. Its details list the monitoring sources, including container identifiers when available. Container SSH endpoints can report their own cgroup v2 CPU and memory usage alongside visible GPU metrics.

## Quick start

Run Wattline on macOS or Linux with Python 3.11 or newer and OpenSSH. Linux targets require Python 3. Windows targets require OpenSSH Server, Windows PowerShell and read access to CIM. NVIDIA metrics require a working nvidia-smi on the target.

~~~sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
cp config.example.json config.json
wattline --config config.json
~~~

Open [the local workbench](http://127.0.0.1:8090/) and choose **新增机器**.
For a supported Linux target you can let Wattline set up key-only collection
with a one-time password. The existing SSH option accepts an IP, hostname or SSH
alias and uses the public-key login and verified host trust of the account
running Wattline. Windows still uses that option and requires a trusted ED25519
server key, whose fingerprint it pins.

### Enroll Linux with a Wattline-managed SSH key

Enter the target IP or hostname and an authorized, low-privilege monitoring
account. Confirm the displayed host fingerprint against a trusted source, such
as the target console or its administrator. Only then enter the account password.
Wattline uses it for this installation request only and does not save it.
Successful enrollment requires a separate connection using only the instance
key and a usable first collection. Subsequent polls do not use the password,
host SSH aliases, personal identities or an SSH agent.

Automatic setup needs OpenSSH 8.4 or newer, `ssh-copy-id`, direct access to
Linux port 22, and an account with password access and a standard writable
authorized-keys file. Use the existing SSH option for Windows, SSH aliases,
custom ports or jumps, or targets that cannot use automatic setup. If the
host key legitimately changes, verify the new fingerprint independently and
have the operator remove the stale entry from the instance's managed
`known_hosts` before enrolling again. Do not bypass host verification.

Wattline keeps the same dedicated key and host trust in `data_dir/ssh/` across
restarts, upgrades, and Compose container replacement. Keep the private key
and backups restricted. The optional read-only external SSH mount remains
independent. A failed enrollment can leave the public key on the target even
when no node was saved. Removing a managed node only stops local monitoring and
removes its local configuration and data. To revoke key access, remove the
corresponding public key from the target account yourself. The managed public
key is `data_dir/ssh/id_ed25519.pub`.

For verified Linux targets that also provision people’s SSH keys, collection
and provisioning use this same platform key. Register one or more public keys
in the people list or person detail. Saving new assignees from machine detail
or submitting them on the allocation canvas queues their enabled keys for
eligible, verified targets. Removing an assignee does not revoke SSH access.
The bilateral usage lists show verified Wattline writes, not current access. See
[person SSH grants](docs/person-ssh-grants.md) for setup and target trust.

The example configuration starts with an empty machine list. Machine settings and monitoring samples are stored under the configured data directory. Relative paths are resolved from the JSON configuration file.

### Direct HTTP access

Ordinary mode listens on `0.0.0.0:8090` by default. Open
`http://<host-ip>:8090/` using the machine's IP address from any network that
can reach that port. There is no need for nginx, Tailscale Serve, a certificate,
or a Wattline account. Clients admitted to the site can read and edit,
including managing personnel SSH keys and triggering delivery by assigning a
person. If Basic authentication is configured, it still applies site-wide.
Use the host's routing, firewall and any network access rules to decide who can
reach it. This includes routable public interfaces, not just your LAN or Tailnet.

Set `"bind_host": "127.0.0.1"` before restarting an upgrade if the existing
installation must stay local-only. You can also bind a specific local IP
(IPv6 without brackets in JSON, with brackets in the URL). Set `port` to
change the port. Use the IP literal or `localhost` in the URL. Arbitrary DNS
names are rejected to protect against DNS rebinding. Browser writes must be
same-origin. An optional `viewer_password_file` enables HTTP Basic
authentication for the dashboard and API, but does not encrypt traffic.

Archive analysis keeps a temporary workspace per browser session. The HTTP
session cookie stays on that host and is not readable by JavaScript, but it
cannot be marked Secure over plain HTTP. If the browser blocks or clears
cookies, it cannot recover its temporary workspace. The same capacity limits
apply in both modes (two workspaces per session, eight per process). Idle
workspaces expire after 15 minutes. At capacity, HTTP can also reclaim the
oldest idle workspace from the current session when opening another machine.
Use the
[private HTTPS mode](docs/team-deployment.md) for transport protection,
especially if sending credentials over an untrusted network.

### Registration and history settings

The registration API and file configuration accept `target_os: "linux"` or
`target_os: "windows"`. Omitted values default to Linux, including in older
registrations. A file-configured Windows SSH target uses its SMBIOS UUID in
32-character lowercase hexadecimal form without hyphens for `expected_host_id`.
To roll back to a binary released before Windows support, use a consistent
pre-upgrade data backup if Windows registrations were created.

For opt-in private HTTPS access, see [private team deployment](docs/team-deployment.md) and
[optional Feishu notifications](docs/feishu.md).

Daily history maintenance runs at 03:00 in the configured archive_timezone (UTC by default). The [example configuration](config.example.json) can be copied and customized locally.

## Deploy with Docker Compose

Use a trusted Linux host running Docker Engine and the `docker compose` plugin.
Wattline uses `network_mode: host` with no `ports:` mapping. In ordinary
mode the default listener is reachable on the Docker host's routable IPv4
interfaces, subject to network and firewall rules. Use `bind_host` to limit
the interface, or configure private HTTPS mode to keep the backend on
loopback. Run one Wattline instance per data directory.

On macOS, Docker Desktop 4.34+ requires explicitly enabling host networking
and does not support it with Enhanced Container Isolation. Docker Desktop
ingress and file permissions have not been verified for this deployment. With
other VM-backed engines, confirm which Linux guest network the Engine uses.
If the macOS host cannot reach it, check from the Linux guest, or use the native
installation. Do not add port forwarding or switch to a wildcard bind to make
private server mode work. See [Docker host networking](https://docs.docker.com/engine/network/drivers/host/).

### Start an empty instance

From the repository root on Linux, check that `docker context show` selects
the intended Docker host. Use an unused port on that host. The example uses
8090. If needed, edit the JSON with `sudoedit` and substitute the new port in
the checks below. These commands are for the first install only.

~~~sh
umask 077
mkdir -p wattline-local
sudo install -d -m 0700 -o 10001 -g 10001 wattline-local/config wattline-local/data
sudo install -m 0600 -o 10001 -g 10001 docs/examples/config.compose.example.json wattline-local/config/config.json
docker compose config -q
docker compose build
docker compose up -d --wait
docker compose ps
docker compose logs --tail=50 wattline
curl --noproxy '*' --fail http://127.0.0.1:8090/api/snapshot
sudo ss -ltn 'sport = :8090'
~~~

On the Docker host you should see `0.0.0.0:8090` with the empty example.
Open `http://127.0.0.1:8090/` on that host or
`http://<docker-host-ip>:8090/` from an allowed client. If you set a specific
bind, substitute that address in the curl and browser checks. The health
probe follows the effective address and port, including in Basic and private
HTTPS modes. The app runs as UID/GID `10001:10001`. The Engine
must see that ownership on the mounted files. Keep `data_dir` at
`/var/lib/wattline/data` in the JSON. `WATTLINE_CONFIG_DIR` and
`WATTLINE_DATA_DIR` can select different existing host directories. Optional
JSON-relative files, such as a local `viewer_password_file`, can live in
the mounted configuration directory, which is read-only in the container.

Use `docker compose restart wattline` after editing `config.json` and
`docker compose logs -f wattline` to follow logs. Stop with
`docker compose stop`. Use `docker compose down` to remove the container;
the bind-mounted data and configuration directories remain. Use the same
project name and the same Compose files on each command.

### Private team access and SSH collection

For private HTTPS, add `"server": {"host": "wattline.example.ts.net"}` to
`config.json` using your exact Serve HTTPS hostname, without a scheme or port.
Remove any non-loopback `bind_host` entry. Private HTTPS automatically binds
to `127.0.0.1` and only accepts that value if it is explicitly set.
Restart Wattline. Point private Tailscale Serve on the same Docker host at
`http://127.0.0.1:8090` (or the configured port) in your deployment session.
In this mode, a plain local `curl` is denied. Confirm `docker compose ps`
reports healthy, verify the loopback bind, then test the HTTPS endpoint from
admitted and denied Tailnet devices. Tailnet policy controls who can access
the workbench. Anyone admitted can also edit it. Never publish the backend
or enable Funnel. See [private team deployment](docs/team-deployment.md).

Managed Linux enrollment uses the existing writable data mount and does not
require an SSH mount. To use the existing SSH option, prepare a directory on
the Docker host holding only a dedicated external monitoring identity, SSH
config and verified `known_hosts` entries. Keep the directory at mode `0700` and the
files (including private keys) at mode `0600`. For example, prepare it with
`sudo install -d -m 0700 -o 10001 -g 10001 wattline-local/ssh`, then use
`sudo install -m 0600 -o 10001 -g 10001` to install each dedicated file.
Do not mount a personal `.ssh`, the host home, or an agent socket. The target
must authorize the monitoring public key for its monitoring account. Verify
the server host key independently before adding it to `known_hosts`.

~~~sshconfig
Host monitor-node
    HostName monitor-node.example.internal
    User monitor
    IdentityFile /home/wattline/.ssh/monitor_ed25519
    IdentitiesOnly yes
    UpdateHostKeys no
~~~

With that alias in `wattline-local/ssh/config`, recreate the service with
the read-only override and inspect the alias without connecting:

~~~sh
docker compose -f compose.yaml -f compose.ssh.yaml up -d --wait
docker compose -f compose.yaml -f compose.ssh.yaml exec -T wattline ssh -G monitor-node
~~~

Use both `-f` flags on subsequent commands if using the override.
`WATTLINE_SSH_DIR` can select another dedicated host directory. Use container
paths such as `/home/wattline/.ssh/monitor_ed25519` in SSH config, and make
sure DNS and the SSH destination/port are reachable from the Docker host's
network. The macOS CLI host's SSH aliases, network and keychain are not
automatically available in a Linux guest. For optional Feishu bot dependencies,
build with `WATTLINE_INSTALL_FEISHU=1 docker compose build` and follow the
[Feishu guide](docs/feishu.md). Keep tokens/config out of the build context.

### Back up, upgrade, and restore

Stop the only writer before backing up. In the default layout below, the
archive includes the complete `data` and `config` trees, including SQLite,
any `-wal`/`-shm` sidecars, and `cold/` archives. Adapt the paths if you use
custom bind sources. Keep the backup private and copy it somewhere safe.
Back up any separately mounted SSH files and secrets in your protected
credential store. Use the SSH override flags throughout if enabled.

~~~sh
umask 077
stamp=$(date -u +%Y%m%dT%H%M%SZ)
backup="wattline-local/backups/$stamp"
mkdir -p "$backup"
git rev-parse HEAD > "$backup/revision"
old_image=$(docker compose images -q wattline)
rollback_image="wattline-rollback:$stamp"
docker image tag "$old_image" "$rollback_image"
docker image save -o "$backup/image.tar" "$rollback_image"
printf 'services:\n  wattline:\n    image: %s\n' "$rollback_image" > "$backup/rollback.yaml"
docker compose stop
sudo tar -C wattline-local -cpf "$backup/state.tar" config data
sudo chmod 0600 "$backup/state.tar"
sudo tar -tf "$backup/state.tar" >/dev/null
~~~

Only proceed once the image and state backups succeed. Update a clean
deployment checkout to the reviewed revision (for example, `git pull --ff-only`
on its deployment branch). Then run `docker compose config -q`,
`docker compose build` and `docker compose up -d --wait`, and repeat the
startup, data and access checks. If you built with Feishu support, set the
same build argument on the upgrade. Do not point a fresh installation at a
live instance's data directory. A self-managed Compose setup or a native
instance is **not** automatically imported by this file.

To roll back, use the `backup` path from before the upgrade. Stop Wattline,
preserve the upgraded data outside the restored directories, restore the
snapshot with numeric ownership, and start the saved image with the old
Compose revision. Do not run an older binary against a database upgraded by
the newer release. If managed SSH registrations were created, an older binary
that does not recognize them requires restoration of the pre-upgrade data
backup even though no new SQLite tables are needed.

~~~sh
docker compose stop
sudo mv wattline-local/config "$backup/config.after-upgrade"
sudo mv wattline-local/data "$backup/data.after-upgrade"
sudo tar --numeric-owner -C wattline-local -xpf "$backup/state.tar"
git switch --detach "$(cat "$backup/revision")"
docker image load -i "$backup/image.tar"
docker compose -f compose.yaml -f "$backup/rollback.yaml" up -d --wait --no-build
~~~

If SSH collection is enabled, include `-f compose.ssh.yaml` before the
rollback override. Keep using the rollback override until deliberately
switching back to an upgraded deployment.

## Reuse SSH connections for Linux polling

Wattline defaults to reusing OpenSSH connections for scheduled collection from
Linux SSH machines without a Wattline fingerprint pin. Existing configurations
use this default without a new field. The account running Wattline needs
working public-key login and an already trusted OpenSSH host key. Wattline
checks the machine ID and boot evidence on every poll.

Each eligible sampler keeps one authenticated connection and one remote SSH
session open across polls. The bundled probe exits when the session ends and
requires no installation. The sampler uses a direct SSH connection without a
control socket. It closes after 30 seconds idle and renews before the first
poll at or after five minutes. Changes to OpenSSH trust or credentials take
effect at the next handshake. Restart Wattline to apply them sooner. The server
can audit session openings and closings at renewal and disconnect, including
when polls are spaced farther apart than the idle limit. After a failed poll
Wattline retires that session and tries again at the next scheduled round.

Open **全局配置 / Global configuration** to manage SSH polling connection
reuse. Choose **使用配置文件设置 / Use configuration file setting**,
**开启 / Enabled**, or **关闭 / Disabled**. The dialog shows the saved effective
value and its source. An explicit page setting is stored in SQLite and takes
precedence over the top-level `ssh_poll_reuse` in the startup JSON. The inherit
choice clears the page override. It keeps an existing JSON `false` disabled
and uses the built-in enabled default when JSON omits the setting.

Saving from the page applies immediately without restarting Wattline. Disabling
waits for any current reused probes to finish, closes their private connections,
and uses a new verified connection for each later poll. Editing the JSON file
still requires restarting Wattline, and it takes effect for reuse when the page
inherits. Enrollment, identity checks, pinned Linux nodes and Windows nodes use
separate SSH handshakes.

Existing data upgrades with no page override. To return to the previous SQLite
schema, restore a consistent pre-upgrade data backup. For the JSON-only version,
set the desired value in the startup JSON before starting the service. Remove
the JSON field for a version that predates `ssh_poll_reuse`.

## Tests

~~~sh
python -m pip install -e '.[test]'
python -m pytest -q
~~~

The frontend uses native HTML controls, CSS Grid and container queries. Current
Chrome, Edge, Firefox and Safari are the intended browser targets; without
container query support, the machine table remains horizontally scrollable.

Run the isolated browser checks with synthetic fixtures. The people directory
and assignees check also uses the in-process API and temporary SQLite. No HTTP
server, collection, or SSH connection is started:

~~~sh
python -m pip install -e '.[test,browser-test]'
python -m playwright install chromium
node tools/test_i18n.cjs
python tools/browser_smoke.py
python tools/resource_browser_smoke.py
python tools/planning_browser_smoke.py
python tools/ssh_grants_browser_smoke.py
~~~

Screenshots are written to the ignored `artifacts/` directory. An existing
Chromium binary can be supplied with `--browser /path/to/chromium`.
To run the grant UI against actual plain HTTP, pass `--http-address` with a
local non-loopback private IPv4 address. This opt-in test binds an ephemeral
port, accepts only the local peer address, and still uses synthetic SQLite
and a mocked SSH transport.

See [frontend design system](docs/frontend-design-system.md) for standing UI
tokens, CSS layer rules, component anatomy, accessibility invariants, and the
new-component checklist, and [design and verification notes](docs/frontend-redesign.md)
for guidance sources, coverage, compatibility, and review handoff.

## Product version

The version in `pyproject.toml` is the release source for the installed
package, `wattline --version`, and the workbench version shown in its header
(from `GET /api/snapshot` as `product_version`). Reinstall an editable checkout
after changing the version to refresh its package metadata.

Wattline uses three numeric segments. Increase **major** for a large feature,
major refactor, or incompatible public API change, **minor** for functional
additions, and **patch** for bugfix-only batches. Reset every lower segment to
zero when increasing a higher one. Wattline follows the number form and reset
rules of [SemVer 2.0.0](https://semver.org/), but major advances can also signal
a substantial product or architecture change without an incompatible API
change. A version bump on its own does not create a tag or a Release.

## Development changes

All source, tests, configuration, dependency, build script, and repository
documentation changes follow the versioned [repository instructions](AGENTS.md)
and [OpenSpec workflow](openspec/README.md). Frontend UI additions and style
changes must also follow the [frontend design system](docs/frontend-design-system.md)
to keep new components consistent across views. Use the six unchanged official
skills in `.agents/skills/` and the pinned OpenSpec CLI **1.14.2**.

The [AN-25 retrospective](docs/history/an25-frontend-retrospective.md) records
the frontend work merged in PR #2, its independent review and known limitations.
It was written after implementation; that frontend change did not use OpenSpec.
Product maintenance delivers reviewed main commits. Instance updates remain a
separate deployment session requested by the user.

## Dashboard workspace

Choose **新增设备 / Add device** to register a CPU or GPU machine, a NAS, or a
shared storage cluster. Storage may be registered before an adapter is
available. Pending records show unavailable readings. Storage adapters are
read-only collectors that report a stable logical identity, sample time,
observation scope, capacity and health. An adapter may also report throughput,
pools, members and verified logical children. The browser check injects a
synthetic adapter. Vendor integrations require a separate adapter.

Use **资源管理 / Resource management** to maintain rooms, clusters and the
directory. A device can belong to one room and multiple clusters. Room and
cluster pages link to each other and list their devices. Removing a group
detaches its links and preserves device records and history.

The overview shows online devices, visible GPUs and GPU power above persisted
alerts. The power card reports current draw and rated power with separate
coverage of visible GPUs. Rated power uses the GPU default power limit reported
by NVIDIA and appears when the live sample includes it. Rooms and
clusters offer a 24-hour chart based on current machine membership. Machine
and group views select CPU and memory independently, using a valid host reading
first and a valid container reading when needed. Each machine contributes once
per metric. Measured memory use counts toward usage coverage even when a limit
is missing, and memory percentages report coverage of comparable used and total
pairs. GPU totals use unique visible devices. Machine details identify the sources
of current CPU and memory readings. Use the history source selector in a machine
with several endpoints to see an original endpoint's recent or archived
readings. The alert center shows first and most
recent observations, verified recovery and administrative closure.

Use **使用安排 / Usage schedule** to see who was assigned to each machine and
when monitoring reported an anomaly. Assignment spans begin at the tracking
baseline. Existing records have an unknown start, and a blank assignment does
not mean a machine is idle. Use the machine links for the original detail
and hardware trends.

In **分配画布 / Allocation canvas**, a solid frame represents a room and a dashed
frame represents a cluster. Reposition frames or use layout-only mode to
change only the browser layout. Use the right-hand inspector to edit
relationships and save the draft as a batch. Task notes are reference labels,
not jobs or machine assignees. On narrow screens use the equivalent editor
in each device card. Keyboard users can select an item, press the arrow keys
to nudge layout or press M on a machine to open its editor. Freehand panning
and corner resizing only change presentation.

A room can name one owner. A device or cluster can specify one directory
person, Shared, or no assignment. Existing multiple-assignee records remain
visible and persist through unrelated edits. The machine assignment API still
accepts `person_ids`. Clients using the new modes can also send `mode` with
`person`, `shared`, or `unset`. Assignments are operator notes independent of
GPU process ownership and SSH configuration.

Startup applies the SQLite schema upgrade and retains existing registry, people,
SSH identity and history keys. Keep a consistent pre-upgrade data backup.
Restoring that backup is required for rollback to a binary using the previous
schema version.

Use the arrow beside Wattline to collapse navigation into a narrow
machine-identity rail. Each machine keeps a monochrome model silhouette: B300 as
a heavy rack, RTX PRO 6000 as a dual-slot card, GB10 / DGX Spark as a compact
box, RTX 5090 as a dual-fan card, and a generic host when the observed device
model is missing, blank, unknown, ambiguous or the inventory is incomplete.
Offline machines keep the last known silhouette when their retained inventory is
complete and trusted. The status light stays independent. Machines that share a
silhouette show a short instance suffix, and identical instance names also differ
in their accessible names and tooltips; hover or keyboard focus reveals the
instance name and every available full model name. Model changes seen by a normal
poll refresh the rail and overview without navigating. Select a
machine to open it, or expand to restore names. The density preference is saved
locally when browser storage is available.

The **人员名单 / People directory** has a dedicated primary navigation entry.
Changes saved in its editor appear in the list after **关闭名单 / Close
directory** without a page reload. Resource management remains the entry for
rooms, clusters, and machines.

Machine details show the observed hostname when available, the registered
address, and the system model if it can be read without elevated privileges.
An optional registered machine description is a fallback. The page separates
CPU, GPU, memory, storage, and live network observations. SSH login evidence
is no longer displayed there. SSH access and monitoring are unchanged.

The live **网络吞吐 / Network throughput** panel shows receive and transmit per
non-loopback interface, with rate units and the elapsed time between samples.
It uses the existing system check on Linux hosts with a native, readable
network view. It does not sum overlapping interfaces or estimate link
utilization. The first sample, missing or stale reads, resets, container-only
observations, and Windows show no verified rates. No cumulative counters or
network rates are added to history.

Existing configurations and historical samples still load. A stored
`machine_description` is an additive settings field. If downgrading to a
version without this field, restore the pre-upgrade settings backup rather
than using the new settings with an older reader.

Machine trends use the full content width. Choose a metric and **全页展示 / Focus
charts** for a single large plot, then toggle additional metrics to compare them
vertically. For example, choose **GPU 功耗 / GPU power**, **24 小时 / 24 hours**,
enter focus mode and select **GPU 利用率 / GPU utilization**. At least one plot
stays selected. Use **返回工作台 / Return to dashboard** or Escape to return;
Escape first clears an active chart reading. Each chart also offers a sample
table under **查看图表数据 / View chart data**.

From machine details, choose **历史归档分析 / Archive analysis** to see the
machine's available history, including the last seven days, older samples still
in the local metrics database, and gzip archives. The workbench shows progress
while it prepares the analysis. The start and end dates default to the first
and last days with samples. Choose a metric and inclusive dates, then apply the
filters. Dates and chart times follow `archive_timezone`. The view uses the
samples available when the analysis was prepared. The temporary analysis expires
after 15 minutes of inactivity. Open it again to rebuild it.

The hardware table below trends combines each GPU’s status and measurements
with current process PID, account, ownership evidence, VRAM, start time and
elapsed runtime at sampling. Start times use the browser's time zone. Both
timing values show **Unknown** when they cannot be verified or are absent
from an older snapshot. On small containers the table becomes labeled device
cards. Its named region can also be
scrolled with the keyboard. Select a GPU to open details, close with the visible
button or Escape, or use **查看此 GPU 趋势 / View this GPU’s trends** to inspect
that device’s history. CPU, memory, logical CPU count/load and system facts
remain above trends. See the [archived dashboard layout change](openspec/changes/archive/2026-11-20-add-dashboard-focus-layout/closeout.md)
for implementation verification, independent review and integration status.

Windows CPU usage uses the current formatted Windows processor counters when
they account for every reported logical processor. This also applies to the
first sample after reboot. System volume readings follow the volume hosting
Windows. Load average is unavailable on Windows. Host history stays with the
SMBIOS identity and GPU history uses the card UUID.

Windows GPU process views show up to five rows per card. Rows with reported
VRAM sort by descending VRAM, followed by unknown values. Ties use ascending
PID. Both views show how many observed rows were omitted. The dashboard uses
all observed records for occupancy and totals. Windows NVIDIA process
enumeration is treated as partial, so an empty list leaves occupancy unknown.
WDDM can leave per-process VRAM unavailable even when card-level VRAM and
other measurements are available.
