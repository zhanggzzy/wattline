# AN-266 implementation verification

Development started at Wattline main commit `213a92e9c0857643794cdcbb203aa3d2da1c2f30`, which also matches the supplied deployment baseline. The implementation is associated with OpenSpec change `reuse-linux-poll-ssh-session`.

## Isolated Linux OpenSSH

The container had only loopback networking and used temporary keys, a temporary SSH client configuration, synthetic Linux host inputs and temporary SQLite data. The fixture added a container-local syslog receiver for PAM and used the sshd log for accepted public keys. It verified server-observed TCP source ports and independently counted each invocation of the normal Linux probe. A Docker init process reaped orphaned fixture processes after a forced server-side disconnect.

The run used the local ARM64 Linux fixture image `wattline-an258-ssh`, image ID `sha256:2fb5c217c298f41b4eb06700e0f558de8160841463f8cd5a140cde0b9df26a66`, with Python 3.12.16 and Docker client/server 29.10.0 / 29.5.2. To create the fixture image if absent, run:

~~~sh
docker build -t wattline-an258-ssh \
  -f openspec/changes/archive/2026-12-01-reuse-linux-poll-ssh/ssh-fixture.Dockerfile .
~~~

Run from the repository root. The paths below point to the archived fixture. The original runs used the active change directory.

~~~sh
fixture=openspec/changes/archive/2026-12-01-reuse-linux-poll-ssh-session/verify-ssh-session.py
docker run --rm --init --network none --pull never \
  --mount "type=bind,src=$PWD,dst=/wattline,readonly" \
  -e PYTHONPATH=/wattline -e PYTHONDONTWRITEBYTECODE=1 \
  wattline-an258-ssh python "$fixture" --scenario cadence --interval 10
docker run --rm --init --network none --pull never \
  --mount "type=bind,src=$PWD,dst=/wattline,readonly" \
  -e PYTHONPATH=/wattline -e PYTHONDONTWRITEBYTECODE=1 \
  wattline-an258-ssh python "$fixture" --scenario faults
~~~

The cadence run exited 0.

~~~text
OpenSSH_9.2p1 Debian-2+deb12u10, OpenSSL 3.0.22 25 Aug 2026
reuse: 3 complete persisted samples; gaps=[9.826, 9.823]s; TCP ports=[38240, 38240, 38240]; public-key/PAM opened/closed=1/1/0 while sampling
live disable retired the same session: public-key/PAM opened/closed=1/1/1
disabled: 3 complete samples; TCP ports=[59192, 59574, 59498]; public-key/PAM opened/closed=3/3/3
~~~

With a ten-second interval and the JSON field omitted, each sample verified its boot and machine evidence and returned CPU, memory, and system measurements. The fixture verified fresh CPU deltas, three SQLite rows and a single server-side remote worker. The off path used a live override through the service's existing configuration entry point. The fixture intentionally set an external OpenSSH control path in the client configuration and verified that no socket was created there.

The fault run used a separate container and a three-second interval to measure recovery at the next scheduled slot. The run exited 0.

~~~text
OpenSSH_9.2p1 Debian-2+deb12u10, OpenSSL 3.0.22 25 Aug 2026
disconnect: one attempted request, retired both processes, recovered on the next 3s slot
timeout: one attempted request, retired both processes, recovered on the next 3s slot
malformed: one attempted request, retired both processes, recovered on the next 3s slot
oversized: one attempted request, retired both processes, recovered on the next 3s slot
fresh handshake rejected an untrusted host key; every sample validated machine and boot identity
machine disable and removal reaped the local SSH client and remote probe
service shutdown during a blocked probe reaped both processes; no control sockets were created
~~~

The fault fixture also verified that the native JSON value `false` began with a one-shot sample, and that a live explicit enable selected the long session. It changed the trusted host-key entry, the fixture machine ID, and the boot record separately. It asserted the expected offline or unknown state with no metrics, the applicable probe count, and recovery after restoring valid evidence.

## Repository checks

~~~sh
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest -q tests/test_ssh_polling.py tests/test_global_configuration.py \
  tests/test_windows.py tests/test_monitor.py
.venv/bin/python -m py_compile wattline/collector.py wattline/host_probe.py \
  wattline/service.py wattline/transport.py tests/test_ssh_polling.py \
  openspec/changes/archive/2026-12-01-reuse-linux-poll-ssh-session/verify-ssh-session.py
node --check wattline/static/monitor.js
OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 \
  validate reuse-linux-poll-ssh-session --strict
git diff --check
git diff --cached --check
~~~

On macOS ARM64 with Python 3.11.17, the baseline passed 101 tests and the implementation passed 107 tests, each with the existing Starlette TestClient deprecation warning. The focused suite passed 89 tests with the same warning. Both test commands exited 0. The Python, JavaScript and Git whitespace checks exited 0 without output. OpenSpec reported `Change 'reuse-linux-poll-ssh-session' is valid`.

## Coverage limits and handoff

The live SSH run used Linux loopback. GPU hardware, live pinned Linux and Windows servers, jump hosts, a prolonged network partition and real Wattline deployments were outside live coverage. Pinned Linux, Windows and local collection, the configuration priority and failure paths have repository regression coverage. Idle and five-minute renewal were exercised with an accelerated subprocess test. The remote watchdog bounds an abandoned probe, while sshd or network timeouts govern when a physically unreachable server can detect its TCP peer has vanished.

The fixture counts use only temporary keys and container-side logs. The existing deployment and previously collected operator SSH logs were outside this verification. The implementation commit, tree, baseline and patch checksum are in the AN-266 handoff attachment.

## Independent review

Reviewer-DeepSeek (DeepSeek 4.1 Flash) passed AN-265 without required changes. The reviewer applied the AN-266 patch to base `213a92e9c0857643794cdcbb203aa3d2da1c2f30` and reproduced tree `dd19e456c48cc971ad5beaee0ae8ea66051c7905`. The baseline passed 101 tests, the changed tree passed 107, the focused suite passed 89, and syntax, whitespace and OpenSpec strict checks passed.

The independent 10-second Linux OpenSSH run verified three complete persisted samples over one TCP source port and counted one public-key authentication, one PAM open and zero PAM closes during sampling. A live policy disable raised the close count to one, followed by three independent connections with three authentications and three PAM opens and closes. The separate fault run recovered on the next scheduled slot after disconnect, timeout, malformed or oversized output, and confirmed cleanup and host-key, machine and boot identity checks. The reviewer noted a timing edge near the 30-second idle boundary where an arriving request can miss one slot and recover on the next scheduled poll. The 10-second cadence run did not encounter it. Five-minute renewal was covered with an accelerated test.

## Local delivery

The coordinator reran the full 107-test suite, JavaScript syntax and Git whitespace checks. Both isolated OpenSSH fixtures exited 0. The 10-second fixture observed one TCP connection and one authentication for three successful samples, with PAM opens/closes of 1/0 during reuse and 1/1 after switching it off. Three subsequent one-shot samples each authenticated and opened and closed a distinct session. The fault fixture confirmed next-slot recovery after disconnect, timeout and malformed or oversized responses, and verified fresh host-key checks, per-sample identities and process cleanup.

OpenSpec strict checks passed for this change and all 12 main specs. The local delivery includes the implementation and the specification sync and archive under the same change ID. No deployed process, live monitoring node or operator SSH logs were used for verification.
