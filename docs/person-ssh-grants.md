# Person SSH grants

Assignments and SSH authorizations are separate. Use **Save and provision keys**
to preview the exact keys of newly added people. To provision keys for someone
already assigned, use explicit provisioning from the machine's SSH access panel.
Normal assignment saves, unassignment, canvas changes, and registration do not
connect to the target for key provisioning. Provisioning failures do not undo an
assignment that was saved in the confirmation transaction.

In the people directory, paste one plain line from the person's OpenSSH
public-key file (.pub). There is no upload. The local OpenSSH parser determines
which formats it can read, including RSA, Ed25519 and ECDSA when supported.
Private keys, certificates, authorization options and multiple lines are not
accepted. Comments are not stored as key material. The target must recognize
the same format and its existing sshd policy still decides whether login is
allowed. An ssh-rsa public key can authenticate using RSA/SHA-2. Wattline does
not enable RSA/SHA-1 or adjust server policy.

## Instance setup

Leave provisioning off unless **all** reachable Wattline writers are trusted to
grant SSH access. Use the existing firewall or Tailnet ACL. Host and same-origin
checks do not implement individual roles. Before enabling, check the access
boundary from both allowed and disallowed networks. Keep deployment and
configuration changes separate from candidate verification.

Set the following in the checked instance's startup configuration and restart
through the instance's normal operations procedure. Paths relative to the JSON
file are supported.

```json
{
  "ssh_grants_enabled": true,
  "ssh_grants_identity_file": "/path/to/dedicated-provisioning-identity"
}
```

Create a dedicated SSH identity specifically for this function. Do not use a
personal or collection key, password, or agent. The unencrypted identity file
must be a regular mode-0600 file owned by the Wattline service UID, not a
symbolic link or a hard link. Keep it in an operator-controlled directory or
credential mount. Wattline stages the identity in a private temporary directory,
ignores SSH config and agent, and uses the operator-pinned server host key.
Users' private keys stay on their own workstations.

Set the instance flag back to false and restart to disable. Pending tasks are
cancelled before dispatch on disabled startup. Sending attempts can be
uncertain, even if the client was shut down. History and manual reconciliation
remain available, while remote inspection is disabled. Do not rely on a stop or
a rollback to remove keys.

## Target setup

The first release supports direct Linux OpenSSH targets with a positively
observed host scope that is also the current primary source in Wattline.
Use a pre-existing unprivileged, non-root, non-sudo account. A shared Unix
account does not provide per-person OS identity.

Install the matching Wattline package in a **root-owned and non-user-writable**
location on the target. The controller and target both use the installed OpenSSH
ssh-keygen at /usr/bin/ssh-keygen. Upgrade the helper with the controller before
provisioning newly supported formats. Existing Ed25519 keys and grant history
need no migration. An older helper cannot read a Wattline authorization file
containing a newly supported type, and a rollback does not undo installed grants.
Use an absolute Python path and ensure the user cannot
modify the helper, its environment, its package, or its configuration. The
controller identity opens only the fixed provisioning command, never a general
login. Review the account shell and startup environment. The login account
owns its `.ssh` directory (0700), and the platform file is mode 0600 and
owned by that same account. Keep `StrictModes yes`.

For a target account named `compute-user`, configure that account's effective
`AuthorizedKeysFile` to cover the following three sources:

```text
.ssh/authorized_keys .ssh/authorized_keys.wattline /etc/ssh/wattline/compute-user
```

In the last file (root-owned and readable by the target account), install just
the dedicated provisioning public key with the following option prefix. Use
the actual absolute Python executable from the root-managed installation.

```text
restrict,command="/opt/wattline/venv/bin/python -I -m wattline.ssh_grant_helper --account compute-user --manual authorized_keys --restricted /etc/ssh/wattline/compute-user"
```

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
the target account. Verify and pin the host public key through an independent
trusted channel before enabling the machine binding. Do not use a discovery
handshake alone as proof of identity.

## Connection and verification

Copy the machine-specific SSH command, client configuration or known-hosts
entry from the machine history panel. Verify and install the host key first.
Place the configuration before earlier matching `Host` or `Include` settings,
and inspect the effective values using `ssh -G -T <alias>`.
See [OpenSSH client configuration](https://man.openbsd.org/ssh_config.5#DESCRIPTION).

The people and machine views read the same ledger. Use the standalone history
after the original machine and person have both been deleted. To confirm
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
