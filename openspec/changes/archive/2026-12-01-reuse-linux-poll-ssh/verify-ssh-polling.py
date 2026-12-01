"""Exercise real scheduled Wattline probes and OpenSSH in a network-none test container."""
import argparse
import asyncio
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess
import tempfile
import time

from wattline.collector import Collector
from wattline.config import Config, Machine, MachineSettings
from wattline.service import Monitor
from wattline.transport import command


HOST_ID = 'a' * 32
TARGET = 'isolated-poll'
PORT = 2222
CHECKS = ('cpu', 'memory', 'system')


def run(*args, **kwargs):
    return subprocess.run(args, check=True, capture_output=True, text=True, **kwargs)


def fixture(root):
    proc = root/'proc'
    (proc/'1/root').mkdir(parents=True)
    boot = proc/'sys/kernel/random/boot_id'
    boot.parent.mkdir(parents=True)
    boot.write_text('isolated-boot\n')
    (root/'machine-id').write_text(HOST_ID + '\n')
    (proc/'uptime').write_text('1000.00 400\n')
    (proc/'meminfo').write_text('MemTotal: 102400 kB\nMemAvailable: 76800 kB\n')
    (proc/'loadavg').write_text('0.4 0.6 0.5 1/9 5\n')
    for name in ('host', 'replacement', 'client'):
        run('ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(root/name))
    (root/'sessions').touch()
    forced = root/'probe.sh'
    forced.write_text(f'''#!/bin/sh
printf '%s\n' "$SSH_CONNECTION" >> {root}/sessions
if [ -e {root}/delay ]; then exec sleep 8; fi
count=$(wc -l < {root}/sessions)
printf 'cpu %s 0 20 %s 0 1 3 2\ncpu0 %s 0 20 %s 0 1 3 2\n' \
  "$((100 + count))" "$((400 + count))" "$((100 + count))" "$((400 + count))" > {proc}/stat
exec /bin/sh -c "$SSH_ORIGINAL_COMMAND"
''')
    forced.chmod(0o700)
    (root/'ssh_config').write_text(f'''Host {TARGET}
    HostName 127.0.0.1
    Port {PORT}
    User root
    IdentityFile {root}/client
    IdentitiesOnly yes
    IdentityAgent none
    GlobalKnownHostsFile /dev/null
    UserKnownHostsFile {root}/known_hosts
    ControlMaster auto
    ControlPersist 60
    ControlPath {root}/external-%C
''')
    (root/'sshd_config').write_text(f'''Port {PORT}
ListenAddress 127.0.0.1
HostKey {root}/host
PidFile {root}/sshd.pid
AuthorizedKeysFile {root}/client.pub
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin prohibit-password
UsePAM yes
ForceCommand {forced}
''')
    trust(root, 'host')


def trust(root, key):
    (root/'known_hosts').write_text(f'[127.0.0.1]:{PORT} ' + (root/f'{key}.pub').read_text())


@contextmanager
def server(root):
    Path('/run/sshd').mkdir(exist_ok=True)
    argv = ['/usr/sbin/sshd', '-f', str(root/'sshd_config'), '-E', str(root/'sshd.log')]
    run(*argv, '-t')
    daemon = subprocess.Popen([*argv, '-D'])
    try:
        for _ in range(100):
            if (root/'sshd.pid').exists():
                break
            if daemon.poll() is not None:
                break
            time.sleep(0.02)
        else:
            raise AssertionError('isolated sshd did not start')
        assert daemon.poll() is None, (root/'sshd.log').read_text()
        yield
    finally:
        daemon.terminate()
        daemon.wait(timeout=5)


def ports(root):
    return [int(line.split()[1]) for line in (root/'sessions').read_text().splitlines()]


def control(socket, action):
    return subprocess.run(['ssh', '-F', '/dev/null', '-S', str(socket), '-O', action, 'localhost'],
                          capture_output=True, text=True, timeout=2)


def complete(snapshot):
    assert snapshot['status'] == 'normal', snapshot
    metrics = snapshot['metrics']
    assert snapshot['boot'] == 'isolated-boot'
    assert metrics['cpu_count'] == 1 and metrics['load_average'] == [0.4, 0.6, 0.5]
    assert metrics['memory']['total_bytes'] == 102400 * 1024
    assert metrics['root_disk']['total_bytes'] > 0 and metrics['uptime_seconds'] == 1000


async def verify(root, interval):
    sockets = []
    rejections = []

    async def ssh(argv, payload, timeout):
        if '-O' in argv:
            return await command(argv, payload, timeout)
        before = len(ports(root))
        result = await command([argv[0], '-F', str(root/'ssh_config'), *argv[1:]], payload, timeout)
        if result[0] == 0 and len(ports(root)) > before and '-S' in argv:
            socket_dir = Path(argv[argv.index('-S') + 1]).parent
            sockets.append(next(entry for entry in socket_dir.iterdir() if entry.is_socket()))
        if result[0] == 255:
            rejections.append(result[2])
        return result

    machine = Machine(id=TARGET, ssh_alias=TARGET, mode='ssh', expected_host_id=HOST_ID, require_gpu=False,
                      host_proc=root/'proc', host_machine_id=root/'machine-id')
    old = {'data_dir': 'data', 'machines': [machine.model_dump(mode='json', exclude_unset=True)],
           'interval_seconds': interval, 'timeout_seconds': 1.5, 'gpu_timeout_seconds': 0.5}
    config_path = root/'wattline.json'
    config_path.write_text(json.dumps(old))
    config = Config.read(config_path)
    assert config.ssh_poll_reuse
    monitor = Monitor(config, Collector(config, ssh))

    async def next_sample(service, previous=None):
        async with asyncio.timeout(interval + 6):
            while True:
                result = service.latest.get(TARGET)
                if result is not None and result is not previous:
                    return result
                sampler = service.samplers[TARGET]
                if sampler.done():
                    sampler.result()
                    raise AssertionError('isolated sampler stopped')
                await asyncio.sleep(0.02)

    async def closed(socket, port=None):
        assert not socket.parent.exists()
        assert control(socket, 'check').returncode != 0
        if port is not None:
            async with asyncio.timeout(3):
                while f'Disconnected from user root 127.0.0.1 port {port}\n' not in (root/'sshd.log').read_text():
                    await asyncio.sleep(0.02)

    await monitor.start()
    try:
        samples = [await next_sample(monitor)]
        for _ in range(2):
            samples.append(await next_sample(monitor, samples[-1]))
        for snapshot in samples:
            try:
                complete(snapshot)
            except AssertionError as error:
                raise AssertionError((snapshot, rejections)) from error
        assert all(sample['metrics']['cpu_percent'] == 50 for sample in samples[1:])
        assert len(sockets) == 3 and len(set(sockets)) == 1
        first = sockets[0]
        first_ports = ports(root)
        assert len(first_ports) == 3 and len(set(first_ports)) == 1
        assert control(first, 'check').returncode == 0
        assert (root/'sshd.log').read_text().count('Accepted publickey') == 1
        gaps = [(b['observed_at'] - a['observed_at']) / 1000 for a, b in zip(samples, samples[1:])]
        assert all(abs(gap - interval) < 0.5 for gap in gaps)
        database = config.data_dir/'metrics.sqlite3'
        async with asyncio.timeout(3):
            while True:
                with sqlite3.connect(database) as conn:
                    saved = conn.execute('SELECT COUNT(*) FROM host_ticks WHERE status = ?', ('normal',)).fetchone()[0]
                if saved == 3:
                    break
                await asyncio.sleep(0.02)
        print(f'legacy config: 3 complete persisted samples, gaps={gaps}, '
              f'client ports={first_ports}, public-key logins=1', flush=True)

        delay = root/'delay'
        delay.touch()
        timed_out = await next_sample(monitor, samples[-1])
        delay.unlink()
        assert timed_out['status'] == 'offline' and timed_out['metrics'] is None
        await closed(first, first_ports[0])
        recovered = await next_sample(monitor, timed_out)
        complete(recovered)
        assert sockets[-1] != first and ports(root)[-1] != first_ports[0]
        print(f'timeout closed the old transport, then recovered on TCP port {ports(root)[-1]}', flush=True)

        failed = sockets[-1]
        master = control(failed, 'check')
        pid = re.search(r'pid=(\d+)', master.stderr)
        assert master.returncode == 0 and pid
        os.kill(int(pid[1]), signal.SIGKILL)
        trust(root, 'replacement')
        rejected = await next_sample(monitor, recovered)
        assert rejected['status'] == 'offline' and rejected['metrics'] is None
        assert b'REMOTE HOST IDENTIFICATION HAS CHANGED' in rejections[-1]
        assert len(ports(root)) == 5
        await closed(failed)
        trust(root, 'host')
        complete(await next_sample(monitor, rejected))
        print(f'killed master, rejected untrusted key, then recovered on TCP port {ports(root)[-1]}', flush=True)

        disabled = sockets[-1]
        disabled_port = ports(root)[-1]
        settings = MachineSettings(checks=CHECKS, interval_seconds=interval, enabled=False)
        await monitor.configure(TARGET, settings)
        await closed(disabled, disabled_port)
        assert TARGET not in monitor.samplers
        await monitor.configure(TARGET, settings.model_copy(update={'enabled': True}))
        complete(await next_sample(monitor))
        removed = sockets[-1]
        removed_port = ports(root)[-1]
        assert removed != disabled
        await monitor.remove(TARGET)
        await closed(removed, removed_port)
        assert TARGET not in monitor.samplers
        print('disable and removal closed their masters and private directories', flush=True)
    finally:
        await monitor.close()

    restarted_config = config.model_copy(update={'data_dir': root/'fresh-data'})
    running = Monitor(restarted_config, Collector(restarted_config, ssh))
    await running.start()
    try:
        complete(await next_sample(running))
        closing = sockets[-1]
        closing_port = ports(root)[-1]
        assert control(closing, 'check').returncode == 0
    finally:
        await running.close()
    await closed(closing, closing_port)
    print('service shutdown closed its master and private directory', flush=True)

    config_path.write_text(json.dumps(dict(old, data_dir='opt-out-data', ssh_poll_reuse=False)))
    opt_out = Config.read(config_path)
    assert not opt_out.ssh_poll_reuse
    independent = Monitor(opt_out, Collector(opt_out, ssh))
    before = len(ports(root))
    login_before = (root/'sshd.log').read_text().count('Accepted publickey')
    await independent.start()
    try:
        snapshot = None
        for _ in range(3):
            snapshot = await next_sample(independent, snapshot)
            complete(snapshot)
        separate_ports = ports(root)[before:]
        assert len(separate_ports) == 3 and len(set(separate_ports)) == 3
        assert (root/'sshd.log').read_text().count('Accepted publickey') - login_before == 3
        assert not list(root.glob('external-*'))
        print(f'explicit opt-out: 3 complete samples, client ports={separate_ports}, '
              'public-key logins=3', flush=True)
    finally:
        await independent.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--interval', type=int, default=2, choices=(2, 10))
    options = parser.parse_args()
    print(run('ssh', '-V').stderr.strip(), flush=True)
    # StrictModes validates the authorized-keys directory and its parents.
    with tempfile.TemporaryDirectory(prefix='wl-test-', dir='/root') as temp:
        root = Path(temp)
        fixture(root)
        with server(root):
            try:
                asyncio.run(verify(root, options.interval))
            except Exception:
                print((root/'sshd.log').read_text(), flush=True)
                raise
