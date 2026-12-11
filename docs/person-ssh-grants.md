# Person SSH grants

From the people list, choose **Edit SSH keys**, or open the person's detail
and add a key there. A person can register multiple keys. Paste one plain line
at a time from that person's OpenSSH
public-key file (.pub). There is no upload. The local OpenSSH parser determines
which formats it can read, including RSA, Ed25519 and ECDSA when supported.
Private keys, certificates, authorization options and multiple lines are not
accepted. Comments are not stored as key material. The target must recognize
the same format and its existing sshd policy still decides whether login is
allowed. An ssh-rsa public key can authenticate using RSA/SHA-2. Wattline does
not enable RSA/SHA-1 or adjust server policy.

## Assign and check delivery

Save new assignees in machine detail, or submit the actual assignment change
on the allocation canvas. From a trusted management entry, both actions queue
only the newly added people's enabled keys. There is no separate delivery
button, preview or confirmation. Drafts, ordinary reads, unchanged saves,
existing assignments, key edits, and machine enrollment do not send keys.

An assignment is saved even if the remote delivery fails or the machine is
ineligible. The save status and SSH authorization ledger distinguish queued,
written, already present, failed, cancelled and uncertain results. A later
actual addition does not repeat an already processed fingerprint on the same
target account. A known failed write can be retried on a later addition after
fixing its cause. For an uncertain attempt, use **Read-only check** in the
ledger and reconcile it with the original target before regranting. Wattline
does not retry uncertain writes automatically.

Unassigning only changes the roster. It does not remove a remote key. Pending
work that is no longer authorized is cancelled before sending. A send already
in progress can still complete.

## Instance setup

The workflow is available without a feature flag. Manage SSH access from the
local loopback workbench, the existing authenticated Basic entry, or private
Tailnet HTTPS. Do not expose a management entry to networks or users that
should not be able to grant access. An unauthenticated network client may use
the ordinary dashboard but cannot mutate SSH access state or send keys.
The existing Host, Origin and JSON checks still apply. Basic authentication
should only be used over a protected connection.

Wattline uses its persistent managed platform identity at
`data_dir/ssh/id_ed25519` for both functions. Copy only
`data_dir/ssh/id_ed25519.pub` to the target. Keep the private regular mode-0600
file local to the service UID. The downlink ignores SSH config, agents and
passwords, and pins the independently verified target host key. People keep
their own private keys on their workstations.

## Target setup

Provisioning supports direct Linux OpenSSH targets with a positively
observed host scope that is also the current primary source in Wattline.
Use a pre-existing unprivileged, non-root, non-sudo account. A shared Unix
account does not provide per-person OS identity.

Existing collection-only machines and Windows SSH collection need no target
changes. To support both Linux functions, install the matching Wattline
package in a root-owned, non-user-writable location. Use an absolute Python
path with isolated mode, and keep the executable, login shell and startup
environment trusted. Do not allow client-provided environment to choose the
executable or override SSH session metadata. The login account owns its
`.ssh` directory (0700) and the platform's **person-key output file** (0600).
Keep `StrictModes yes`. Use matching controller and target packages.
The restricted entry accepts only the matching installed probe and the grant
protocol.

For a target account named `compute-user`, configure that account's effective
`AuthorizedKeysFile` to cover the following three sources:

```text
.ssh/authorized_keys .ssh/authorized_keys.wattline /etc/ssh/wattline/compute-user
```

In the last file (root-owned and readable by the target account), install
exactly **one** line for the managed platform public key. Use the real absolute
Python path. Append the actual public key after the options on the same line.

```text
restrict,command="/opt/wattline/venv/bin/python -I -m wattline.ssh_platform --account compute-user --manual authorized_keys --restricted /etc/ssh/wattline/compute-user" ssh-ed25519 <managed-public-key-material>
```

The entry runs the installed Linux probe and the fixed grant/inspection
protocol only. It does not run client-supplied Python or arbitrary commands.
By default it reads /proc and /etc/machine-id. A root-controlled setup using
custom host mounts can pin absolute paths with `--host-proc` and
`--host-machine-id`; the collector must use matching settings.

For an existing externally configured Linux source that needs both functions,
keep its source registration and configure the service's scoped SSH alias
to use this same managed private key, the same account, port and verified
host trust. Use only that `IdentityFile` with `IdentitiesOnly yes`,
`IdentityAgent none`, and `StrictHostKeyChecking yes`. Do not keep a second
Wattline identity authorized on that target. For managed enrollment, use the
existing account and retain the managed key and host pin.

Each additional static manual authorization file under `.ssh` must be listed
with its own `--manual` basename. Keep root-managed restricted paths and
parents free of symlinks and writable only by root. The platform output name
defaults to `authorized_keys.wattline`. Keep operator entries in the manual files
and never redirect the writable platform file at an existing manual source.
Avoid dynamic/custom authorization sources, alternate CA trust, or other file
locations that the helper cannot check. Before binding, inspect effective sshd
settings for the actual login account and client address using `sshd -T -C`.
See [OpenSSH authorized keys](https://man.openbsd.org/sshd.8#AUTHORIZED_KEYS_FILE_FORMAT)
and [OpenSSH server configuration](https://man.openbsd.org/sshd_config.5#AuthorizedKeysFile).

The helper refuses unparseable authorization sources. Existing external
entries are never duplicated or weakened. It serializes by account, replaces
only the platform file atomically, and rereads it before reporting success.
The interface is not a constraint on anyone who already has shell access as
the target account.

Open **SSH public keys and ledger** on the machine. For a previously enrolled
managed SSH source with existing trusted host details and no recorded binding,
the first eligible assignment uses the collection destination and saved host
key to check the restricted entry before sending. Otherwise, save the host,
port, non-root account and
host public key in the SSH panel. Obtain that key through an independent
trusted channel, not from a discovery handshake alone. Saving those details
performs the same pinned, read-only check. Wattline refuses an unsupported
endpoint or a duplicate of the platform authorization in a checked file.
No separate activation or attestation is needed. Saving target information
only verifies the restricted entry. It does not send keys or backfill
existing assignments.

The shared key is not a separation boundary. Anyone holding it can use both
protocols on a target with the combined entry without the Wattline UI. If
that capability is no longer wanted, an operator must change the entry on
the target. Removing the local target binding does not remove remote
authorization, cancel an already sent operation, or revoke installed
personnel keys.

## Connection and verification

Copy the machine-specific SSH command, client configuration or known-hosts
entry from the machine history panel. Verify and install the host key first.
Place the configuration before earlier matching `Host` or `Include` settings,
and inspect the effective values using `ssh -G -T <alias>`.
See [OpenSSH client configuration](https://man.openbsd.org/ssh_config.5#DESCRIPTION).

**Machines used** on a person and **People who used this machine** on a machine
read the same durable writes. Each person and machine pair is listed once, even
if multiple keys were written or the assignment was removed. The lists exclude
pending and failed attempts, uncertain-only results, and manual-only access.
They are not a live access list. Each pair shows the latest evidenced delivery
and latest recorded assignment release. Reassigning does not reset the release
date, and releasing does not revoke SSH keys. Choose **View timeline** from
either side for the same read-only history of assignments, deliveries and
releases. The timeline shows the range of retained events and can load earlier
pages. Unknown dates are not filled in. For legacy resend receipts without
evidence of a distinct write, only the first evidenced delivery of the slot
is dated.

Use the more detailed standalone ledger after
the original machine and person have both been deleted. To confirm
removal, work on the recorded host identity, account and fingerprint, and
verify **both** platform and operator sources. If a prior delivery is uncertain,
first verify the old writer has stopped on that host. A check only records
observation, not removal. A stale version or in-flight delivery requires a new
verification. Never delete a line based solely on its label.

## Synthetic verification

Use the repository virtualenv and run `python -m pytest -q tests/test_ssh_grants.py`
and `python tools/ssh_grants_browser_smoke.py`. For actual SSH, use a disposable
Debian-based Linux image with Wattline's Python dependencies, the test HTTP
client httpx, OpenSSH client and server, and user-management tools. Run from the
repository root. This never publishes a port or contacts a real target.

```sh
docker run --rm --network none --user 0:0 --entrypoint python \
  --env PYTHONPATH=/candidate --env PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,src=$PWD,dst=/candidate,readonly" \
  <local-sshd-fixture-image> /candidate/tests/fixtures/person_grant_openssh.py
```

If you do not have a compatible local fixture image, build one from the
candidate with the repository's build dependencies and Debian OpenSSH packages:

```sh
docker build -t wattline-grant-test-runtime .
docker build -t wattline-grant-test-fixture -f - . <<'DOCKERFILE'
FROM wattline-grant-test-runtime
USER root
RUN apt-get update && apt-get install -y --no-install-recommends openssh-server
RUN python -m pip install 'httpx>=0.28.1,<1'
DOCKERFILE
```

Use `wattline-grant-test-fixture` for the local image in the verification command.
