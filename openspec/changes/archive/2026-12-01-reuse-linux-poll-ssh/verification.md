# AN-258 implementation verification

At checkout, `git rev-parse HEAD origin/main` and `git ls-remote --exit-code origin refs/heads/main` both identified `9d15acbfc25029f551d09103e4c445a33d5390ad`. The Multica handoff records the implementation commit and carries the full Git patch against that baseline. The activity and independent review are tracked in AN-258 and AN-257.

## Isolated OpenSSH

From the repository root, build and run the throwaway Linux fixture. The verification container has only loopback networking. It loads the checked-out source and creates disposable test keys, configuration, Linux probe data, and Wattline history inside the container. The commands below use the fixture's archived path. The original runs used the active change directory.

~~~sh
fixture_dir=openspec/changes/archive/2026-12-01-reuse-linux-poll-ssh
docker build --tag wattline-an258-ssh \
  --file "$fixture_dir/ssh-fixture.Dockerfile" .
docker run --rm --network none \
  --mount "type=bind,source=$PWD,target=/wattline,readonly" \
  -e PYTHONPATH=/wattline wattline-an258-ssh \
  python "$fixture_dir/verify-ssh-polling.py" --interval 10
~~~

The image build and the 10-second run exited 0 on Debian linux/arm64. Output from that run follows.

~~~text
OpenSSH_9.2p1 Debian-2+deb12u10, OpenSSL 3.0.22 25 Aug 2026
legacy config: 3 complete persisted samples, gaps=[10.004, 10.001], client ports=[45482, 45482, 45482], public-key logins=1
timeout closed the old transport, then recovered on TCP port 49562
killed master, rejected untrusted key, then recovered on TCP port 52966
disable and removal closed their masters and private directories
service shutdown closed its master and private directory
explicit opt-out: 3 complete samples, client ports=[52984, 46756, 59014], public-key logins=3
~~~

The fixture used the normal sampler and Linux host probe with CPU, memory, and system checks. It verified boot evidence, measurements, SQLite persistence, the server's observed TCP source port and count of public-key authentications, and actual server-side disconnect records when Wattline retired a live master. The opt-out overrode a control path enabled in the disposable SSH client configuration. The trust test killed the master, replaced the trusted key in the fixture's client file, and confirmed that SSH refused the next handshake until the trusted entry was restored. The same fixture passed at its two-second test cadence.

## Regression and repository checks

~~~sh
.venv/bin/python -m pytest -q tests/test_ssh_polling.py
.venv/bin/python -m pytest -q
node --check wattline/static/monitor.js
.venv/bin/python -m py_compile wattline/transport.py wattline/service.py \
  openspec/changes/archive/2026-12-01-reuse-linux-poll-ssh/verify-ssh-polling.py
OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate reuse-linux-poll-ssh --strict
git diff --check
git diff --cached --check
~~~

The focused tests passed four cases. The full suite passed 97 tests with the same Starlette TestClient deprecation warning as the 93-test baseline. Strict validation reported `Change 'reuse-linux-poll-ssh' is valid`. The syntax and whitespace checks exited 0 with no output. The example configuration loaded with reuse enabled.

## Coverage limits

The live test used Linux loopback and synthetic CPU, memory, and system inputs. The test suite covers Linux pin handling, Windows/pin behavior, local collection behavior, and synthetic GPU probes. The renewal code is covered with an accelerated unit test, and the idle setting is checked in the SSH arguments. The isolated run covered the configured probe cadence, with live Windows, GPU hardware, a macOS SSH transport, multi-hop SSH, an abruptly killed Wattline instance, and the existing deployment outside its scope. Independent review and main integration are tracked separately in the [task list](tasks.md).

## Independent review

Reviewer-DeepSeek (DeepSeek 4.1 Flash) passed AN-257 against the independently replayed implementation tree `bcb5fe10c2e37c2559a49c85dae9f1b316499164`. The reviewer reran all 97 tests, OpenSpec strict validation, and isolated OpenSSH at 10-second and 2-second intervals. An additional six-sample, 50-second run observed one TCP source port, one public-key login, and zero server disconnect messages during sampling. The review found a nonblocking description that overstated how process waiting relates to output pipes. Integration corrected the wording in the design and source comment. The implementation behavior is identical to the reviewed tree.

Mika independently reran all 97 tests, OpenSpec strict validation and the isolated OpenSSH fixture at 2-second intervals. The fixture observed one login for three default-config samples and three logins with explicit opt-out. Timeout recovery, strict host-key rejection after disconnect, and shutdown, disable and removal cleanup passed. The five-minute connection renewal was covered with an accelerated unit test.

## Main integration

The reviewed implementation was integrated as `0f2f400aa29e7d3ea26c85ae124e63e8695ec681` on 2026-12-01. A fast-forward push succeeded and `git ls-remote --exit-code origin refs/heads/main` returned that exact SHA. The publishable commit omits an internal endpoint label from the review artifacts. OpenSpec strict validation passed for the active change and all 12 main specs after syncing the machine-registry requirement.
