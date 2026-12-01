"""Run the Wattline scheduler and an isolated Linux sshd in a network-none container."""
import argparse
import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import runpy
import socket
import sqlite3
import tempfile

from wattline.collector import Collector
from wattline.config import Config, GlobalConfiguration, Machine, MachineSettings
from wattline.service import Monitor
from wattline.transport import command, open_poll_session


OPENSPEC = next(path for path in Path(__file__).resolve().parents if path.name == 'openspec')
PRIOR = OPENSPEC / 'changes/archive/2026-12-01-reuse-linux-poll-ssh'
FIXTURE = runpy.run_path(str(PRIOR / 'verify-ssh-polling.py'))
HOST_ID, TARGET, CHECKS = (FIXTURE[name] for name in ('HOST_ID', 'TARGET', 'CHECKS'))
complete = FIXTURE['complete']

# Insert fault controls around the actual host probe in the isolated fixture.
# One marker is recorded for every invocation of the production monitor().
PROBE_HOOK = """
_monitor = monitor
def monitor(config):
    fixture = Path({root!r})
    with (fixture / 'requests').open('a') as stream:
        print(os.environ['SSH_CONNECTION'].split()[1], file=stream)
    count = len((fixture / 'requests').read_text().splitlines())
    counters = 'cpu {{0}} 0 20 {{1}} 0 1 3 2\\ncpu0 {{0}} 0 20 {{1}} 0 1 3 2\\n'.format(100 + count, 400 + count)
    (fixture / 'proc/stat').write_text(counters)
    action = (fixture / 'action').read_text().strip()
    if action == 'disconnect':
        parent = os.getppid()
        listener = int((fixture / 'sshd.pid').read_text())
        assert parent != listener and b'sshd' in Path('/proc', str(parent), 'cmdline').read_bytes()
        os.kill(parent, signal.SIGKILL)
        os._exit(1)
    if action == 'timeout':
        time.sleep(60)
    if action == 'malformed':
        print('invalid frame', flush=True)
    if action == 'oversized':
        return dict(_monitor(config), warnings=['x' * POLL_RESPONSE_LIMIT])
    return _monitor(config)
"""

FORCED_COMMAND = """#!/usr/bin/env python3
import os
from pathlib import Path
import shlex

root = Path({root!r})
with (root / 'sessions').open('a') as stream:
    print(os.environ['SSH_CONNECTION'], file=stream)
with (root / 'workers').open('a') as stream:
    print(os.getpid(), file=stream)
argv = shlex.split(os.environ['SSH_ORIGINAL_COMMAND'])
assert argv[:2] == ['python3', '-c']
main = "\\nif __name__ == '__main__':\\n"
assert main in argv[2]
argv[2] = argv[2].replace(main, {hook!r} + main, 1)
os.execvp(argv[0], argv)
"""


def setup(root):
    FIXTURE['fixture'](root)
    hook = PROBE_HOOK.format(root=str(root))
    (root / 'probe.sh').write_text(FORCED_COMMAND.format(root=str(root), hook=hook))
    for file in ('action', 'requests', 'workers'):
        (root / file).touch()


@asynccontextmanager
async def capture_pam(root):
    # sshd -E collects OpenSSH messages. PAM sends its own messages to syslog.
    address = Path('/dev/log')
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as listener, (root / 'pam.log').open('wb', buffering=0) as log:
        listener.bind(str(address))
        listener.setblocking(False)

        def record():
            try:
                log.write(listener.recv(16384) + b'\n')
            except BlockingIOError:
                pass

        loop = asyncio.get_running_loop()
        loop.add_reader(listener, record)
        try:
            yield
        finally:
            loop.remove_reader(listener)
            address.unlink()


def counts(root):
    log = (root / 'sshd.log').read_text()
    pam = (root / 'pam.log').read_text(errors='replace')
    return (log.count('Accepted publickey'), pam.count('pam_unix(sshd:session): session opened'),
            pam.count('pam_unix(sshd:session): session closed'))


def requests(root):
    return [int(port) for port in (root / 'requests').read_text().splitlines()]


async def until(predicate):
    async with asyncio.timeout(4):
        while not predicate():
            await asyncio.sleep(0.02)


async def next_sample(monitor, previous=None):
    async with asyncio.timeout(monitor.config.interval_seconds + 5):
        while True:
            sample = monitor.latest.get(TARGET)
            if sample is not None and sample is not previous:
                return sample
            if monitor.samplers[TARGET].done():
                monitor.samplers[TARGET].result()
                raise AssertionError('isolated sampler stopped')
            await asyncio.sleep(0.02)


def assert_gap(before, after, interval):
    gap = (after['observed_at'] - before['observed_at']) / 1000
    assert abs(gap - interval) < 0.5, gap
    return gap


def config_for(root, name, interval, **settings):
    machine = Machine(id=TARGET, ssh_alias=TARGET, mode='ssh', expected_host_id=HOST_ID,
                      require_gpu=False, host_proc=root / 'proc', host_machine_id=root / 'machine-id')
    config = {'data_dir': name, 'machines': [machine.model_dump(mode='json', exclude_unset=True)],
              'interval_seconds': interval, 'timeout_seconds': 1, 'gpu_timeout_seconds': 0.4, **settings}
    config_file = root / 'wattline.json'
    config_file.write_text(json.dumps(config))
    return Config.read(config_file)


def monitor_for(root, config):
    def with_fixture_config(argv):
        return [argv[0], '-F', str(root / 'ssh_config'), *argv[1:]]

    async def run(argv, payload, timeout):
        return await command(with_fixture_config(argv), payload, timeout)

    @asynccontextmanager
    async def open_session(argv):
        async with open_poll_session(with_fixture_config(argv)) as connection:
            yield connection

    return Monitor(config, Collector(config, run, open_session=open_session))


def workers(root):
    return [int(pid) for pid in (root / 'workers').read_text().splitlines()]


async def reaped(local, remote):
    assert local.returncode is not None
    await until(lambda: not Path(f'/proc/{remote}').exists())


async def verify_cadence(root, interval):
    config = config_for(root, 'cadence', interval)
    assert config.ssh_poll_reuse and 'ssh_poll_reuse' not in config.model_fields_set
    monitor = monitor_for(root, config)
    await monitor.start()
    try:
        samples = [await next_sample(monitor)]
        for _ in range(2):
            samples.append(await next_sample(monitor, samples[-1]))
        for sample in samples:
            complete(sample)
        gaps = [assert_gap(before, after, interval) for before, after in zip(samples, samples[1:])]
        assert all(sample['metrics']['cpu_percent'] == 50 for sample in samples[1:])
        session_ports = FIXTURE['ports'](root)
        assert len(session_ports) == 1
        assert requests(root) == session_ports * 3
        await until(lambda: counts(root) == (1, 1, 0))

        def persisted():
            with sqlite3.connect(config.data_dir / 'metrics.sqlite3') as database:
                return database.execute("SELECT COUNT(*) FROM host_ticks WHERE status='normal'").fetchone()[0] == 3

        await until(persisted)
        print(f'reuse: 3 complete persisted samples; gaps={gaps}s; TCP ports={requests(root)}; '
              'public-key/PAM opened/closed=1/1/0 while sampling', flush=True)

        local, remote = monitor.polling_ssh[TARGET].process, workers(root)[-1]
        await monitor.configure_global(GlobalConfiguration(ssh_poll_reuse=False))
        await reaped(local, remote)
        await until(lambda: counts(root) == (1, 1, 1))
        print('live disable retired the same session: public-key/PAM opened/closed=1/1/1', flush=True)
        previous = samples[-1]
        for _ in range(3):
            sample = await next_sample(monitor, previous)
            complete(sample)
            assert_gap(previous, sample, interval)
            previous = sample
        await until(lambda: counts(root) == (4, 4, 4))
        new_ports = FIXTURE['ports'](root)[1:]
        assert len(new_ports) == len(set(new_ports)) == 3 and session_ports[0] not in new_ports
        assert requests(root)[3:] == new_ports
        assert not list(root.glob('external-*'))
        print(f'disabled: 3 complete samples; TCP ports={new_ports}; public-key/PAM opened/closed=3/3/3',
              flush=True)
    finally:
        await monitor.close()


async def verify_failures(root, interval=3):
    config = config_for(root, 'faults', interval, ssh_poll_reuse=False)
    monitor = monitor_for(root, config)
    action = root / 'action'
    identity = root / 'machine-id'
    boot = root / 'proc/sys/kernel/random/boot_id'
    await monitor.start()
    try:
        before = await next_sample(monitor)
        complete(before)
        assert monitor.polling_ssh[TARGET].process is None
        await monitor.configure_global(GlobalConfiguration(ssh_poll_reuse=True))
        before = await next_sample(monitor, before)
        complete(before)

        async def failed(previous, status, *, attempts=1):
            polling = monitor.polling_ssh[TARGET]
            local = polling.process
            remote = workers(root)[-1]
            count = len(requests(root))
            sample = await next_sample(monitor, previous)
            assert_gap(previous, sample, interval)
            assert (sample['status'], sample['metrics']) == (status, None), sample
            assert len(requests(root)) - count == attempts
            assert polling.process is None
            if local is not None:
                await reaped(local, remote)
            return sample

        async def recovered(previous):
            sample = await next_sample(monitor, previous)
            assert_gap(previous, sample, interval)
            complete(sample)
            assert monitor.polling_ssh[TARGET].process is not None
            return sample

        for mode, status in (('disconnect', 'offline'), ('timeout', 'offline'), ('malformed', 'unknown'),
                             ('oversized', 'unknown')):
            action.write_text(mode)
            local = monitor.polling_ssh[TARGET].process
            broken = await failed(before, status)
            action.write_text('')
            before = await recovered(broken)
            assert monitor.polling_ssh[TARGET].process is not local
            print(f'{mode}: one attempted request, retired both processes, recovered on the next {interval}s slot',
                  flush=True)

        identity.write_text('b' * 32 + '\n')
        failed_identity = await failed(before, 'unknown')
        assert '身份' in failed_identity['reason']
        identity.write_text(HOST_ID + '\n')
        FIXTURE['trust'](root, 'replacement')
        auth_before = counts(root)[0]
        rejected_key = await failed(failed_identity, 'offline', attempts=0)
        assert auth_before == counts(root)[0]
        FIXTURE['trust'](root, 'host')
        recovered_key = await recovered(rejected_key)
        boot.write_text('')
        failed_boot = await failed(recovered_key, 'unknown')
        boot.write_text('isolated-boot\n')
        await recovered(failed_boot)
        print('fresh handshake rejected an untrusted host key; every sample validated machine and boot identity',
              flush=True)

        local, remote = monitor.polling_ssh[TARGET].process, workers(root)[-1]
        settings = MachineSettings(checks=CHECKS, interval_seconds=interval, enabled=False)
        await monitor.configure(TARGET, settings)
        await reaped(local, remote)
        assert TARGET not in monitor.samplers and TARGET not in monitor.polling_ssh
        await monitor.configure(TARGET, settings.model_copy(update={'enabled': True}))
        complete(await next_sample(monitor))
        local, remote = monitor.polling_ssh[TARGET].process, workers(root)[-1]
        await monitor.remove(TARGET)
        await reaped(local, remote)
        assert TARGET not in monitor.samplers and TARGET not in monitor.polling_ssh
        print('machine disable and removal reaped the local SSH client and remote probe', flush=True)
    finally:
        await monitor.close()

    shutdown = monitor_for(root, config_for(root, 'shutdown', interval))
    await shutdown.start()
    try:
        first = await next_sample(shutdown)
        complete(first)
        local, remote = shutdown.polling_ssh[TARGET].process, workers(root)[-1]
        count = len(requests(root))
        action.write_text('timeout')
        await until(lambda: len(requests(root)) == count + 1)
        assert shutdown.latest[TARGET] is first
    finally:
        await shutdown.close()
    await reaped(local, remote)
    assert not list(root.glob('external-*')) and not list(Path('/tmp').glob('wl-ssh-*'))
    print('service shutdown during a blocked probe reaped both processes; no control sockets were created', flush=True)


def run_fixture(verify, *args):
    async def run(root):
        async with capture_pam(root):
            await verify(root, *args)

    with tempfile.TemporaryDirectory(prefix='wl-test-', dir='/root') as temp:
        root = Path(temp)
        setup(root)
        with FIXTURE['server'](root):
            try:
                asyncio.run(run(root))
            except Exception:
                print((root / 'sshd.log').read_text(), flush=True)
                print((root / 'pam.log').read_text(errors='replace'), flush=True)
                raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--interval', type=int, default=10, choices=(2, 10))
    parser.add_argument('--scenario', choices=('all', 'cadence', 'faults'), default='all')
    args = parser.parse_args()
    print(FIXTURE['run']('ssh', '-V').stderr.strip(), flush=True)
    if args.scenario in ('all', 'cadence'):
        run_fixture(verify_cadence, args.interval)
    if args.scenario in ('all', 'faults'):
        run_fixture(verify_failures)
