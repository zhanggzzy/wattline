"""Local-only OpenSSH integration fixture for a disposable Linux container.

Run with --network none, the synthetic external credential volume, and
openssh-server + util-linux installed on top of the Wattline candidate image.
Modes: seed (root), exercise (root fixture plus unprivileged Wattline child).
"""
import asyncio
import hashlib
import json
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen

from wattline.collector import CollectionError
from wattline.config import Config, ManagedHostPreflight, ManagedMachineRegistration
from wattline.managed_ssh import EnrollmentError
from wattline.service import Monitor

SSH = Path('/home/wattline/.ssh')
HOST = '127.0.0.1'
ACCOUNT = 'wattline-fixture'
BLOCKED = 'wattline-blocked'
PASSWORD = 'only a disposable fixture'
UID = GID = 10001


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def owner(path, uid, gid, mode):
    os.chown(path, uid, gid)
    path.chmod(mode)


def seed():
    owner(SSH, UID, GID, 0o700)
    run('ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(SSH / 'id_ed25519'))
    run('ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(SSH / 'host'))
    config = SSH / 'config'
    config.write_text(f'Host {HOST}\n    IdentityFile {SSH}/id_ed25519\n')
    key = (SSH / 'host.pub').read_text().split()
    known = SSH / 'known_hosts'
    known.write_text(f'{HOST} {key[0]} {key[1]}\n')
    for path in SSH.iterdir():
        owner(path, UID, GID, 0o600)


def account(name, public=None):
    import pwd
    run('useradd', '-m', '-s', '/bin/sh', name)
    run('chpasswd', input=f'{name}:{PASSWORD}\n', text=True)
    pw = pwd.getpwnam(name)
    ssh = Path(pw.pw_dir) / '.ssh'
    ssh.mkdir()
    authorized = ssh / 'authorized_keys'
    authorized.write_text(public or '')
    if public:
        owner(ssh, pw.pw_uid, pw.pw_gid, 0o700)
        owner(authorized, pw.pw_uid, pw.pw_gid, 0o600)
    return authorized


@contextmanager
def server(host_private, root):
    config = root / 'sshd.conf'
    config.write_text(f'''ListenAddress {HOST}
Port 22
HostKey {host_private}
PidFile {root}/sshd.pid
PasswordAuthentication yes
KbdInteractiveAuthentication no
UsePAM no
PermitRootLogin no
PrintMotd no
AllowUsers {ACCOUNT} {BLOCKED}
''')
    with subprocess.Popen(['/usr/sbin/sshd', '-D', '-e', '-f', str(config)], stderr=subprocess.DEVNULL) as sshd:
        try:
            for _ in range(40):
                result = subprocess.run(['ssh-keyscan', '-T', '1', '-t', 'ed25519', HOST], capture_output=True)
                if result.returncode == 0:
                    break
                if sshd.poll() is not None:
                    raise RuntimeError('fixture sshd exited')
                time.sleep(0.05)
            else:
                raise RuntimeError('fixture sshd did not listen on loopback')
            yield
        finally:
            sshd.terminate()


async def client(case, data):
    config = Config(data_dir=data)
    monitor = Monitor(config)
    await monitor.start()
    try:
        managed = monitor.managed_ssh
        assert managed.ready
        if case in ('enroll', 'recheck', 'restart'):
            # The real external collector uses the read-only mounted identity and trust.
            external = await monitor.collector.identify(HOST, ACCOUNT, 2)
            assert len(external.machine_id) == 32
        if case == 'restart':
            node, = monitor.machines.values()
            assert node.ssh_auth_mode == 'managed'
            assert node.expected_host_id == external.machine_id
            assert monitor.managed_ssh.public.read_text() == (data / 'original-public').read_text()
        if case == 'remove':
            node, = monitor.machines.values()
            trust = managed.read_trust()
            await monitor.remove(node.id)
            assert not monitor.machines and managed.read_trust() == trust
            return
        if case == 'missing_target_key':
            try:
                await monitor.collector.identify(HOST, ACCOUNT, 2, managed=True)
            except CollectionError:
                pass
            else:
                raise AssertionError('external key incorrectly authenticated as managed')
            return
        if case == 'restart':
            node, = monitor.machines.values()
        else:
            scan = ManagedHostPreflight(host=HOST, ssh_user=BLOCKED if case == 'blocked' else ACCOUNT,
                                        ssh_connect_timeout_seconds=2)
            key = await monitor.preflight_managed(scan)
            if case == 'changed':
                # Keep the first scan's token while the driver replaces the server key.
                (data / 'ready').touch()
                for _ in range(100):
                    if (data / 'switched').exists():
                        break
                    await asyncio.sleep(0.05)
                else:
                    raise AssertionError('fixture did not switch sshd key')
            request = ManagedMachineRegistration(**scan.model_dump(), enabled=False, hardware_kind='cpu',
                host_key_token=key['host_key_token'], confirmed=case != 'recheck',
                password='wrong disposable password' if case in ('wrong', 'recheck') else PASSWORD)
            cases = {'wrong':'managed_ssh_login_rejected', 'blocked':'managed_ssh_install',
                     'changed':'managed_ssh_host_changed'}
            try:
                saved = await monitor.register_managed(request)
            except EnrollmentError as error:
                assert error.code == cases.get(case), (case, error.code, error.may_leave_key)
                assert not monitor.machines
                assert error.may_leave_key == (case == 'blocked')
                return
            assert case not in cases, case
            node = monitor.machines[saved['id']]
        sample = await monitor.observe(node)
        assert sample['metrics'] is not None, sample.get('reason')
        from wattline.transport import PollingSSH
        polling = PollingSSH(monitor.collector.open_session)
        try:
            for _ in range(2):
                sample = await monitor.observe_scheduled(node, polling)
                assert sample['metrics'] is not None, sample.get('reason')
            assert polling.sequence == 2
        finally:
            await polling.retire()
        if case == 'enroll':
            (data / 'original-public').write_text(managed.public.read_text())
    finally:
        await monitor.close()


def exercise(data):
    assert {name for name in os.listdir('/sys/class/net')} == {'lo'}, 'requires --network none'
    Path('/etc/machine-id').write_text('a' * 32 + '\n')
    public = (SSH / 'id_ed25519.pub').read_text()
    authorized = account(ACCOUNT, public)
    account(BLOCKED)
    owner(data, UID, GID, 0o700)
    Path('/run/sshd').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        new_key = root / 'new'
        run('ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(new_key))
        cmd = ('setpriv', '--no-new-privs', f'--reuid={UID}', f'--regid={GID}', '--clear-groups',
               '--bounding-set=-all', sys.executable, __file__, 'client')
        def one(case, directory=data):
            run(*cmd, case, str(directory), timeout=50)

        os.environ['HOME'] = str(SSH.parent)
        version = subprocess.run(['ssh', '-V'], capture_output=True, text=True, check=True)
        print(version.stderr.strip(), flush=True)
        with server(SSH / 'host', root):
            one('wrong')
            one('blocked')
            one('enroll')
            installed = authorized.read_text()
            assert len(installed.splitlines()) == 2, 'only one public key should be added'
            one('restart')
            # Eliminate only the synthetic managed target entry while keeping the external key valid.
            authorized.write_text(public)
            one('missing_target_key')
            authorized.write_text(installed)
            one('remove')
            assert authorized.read_text() == installed
            one('recheck')
            assert authorized.read_text() == installed, 're-enrollment must not append the same key'
        other = Path('/tmp/other-fixture-data')
        other.mkdir()
        owner(other, UID, GID, 0o700)
        child = None
        try:
            with server(SSH / 'host', root):
                child = subprocess.Popen([*cmd, 'changed', str(other)])
                for _ in range(100):
                    if (other / 'ready').exists():
                        break
                    if child.poll() is not None:
                        raise RuntimeError('fixture client exited early')
                    time.sleep(0.05)
                else:
                    raise RuntimeError('fixture preflight did not complete')
            with server(new_key, root):
                (other / 'switched').touch()
                assert child.wait(timeout=20) == 0
                assert authorized.read_text() == installed
        finally:
            if child and child.poll() is None:
                child.kill()
                child.wait()
        print('PASS: real one-shot password install, failure stages, external read-only identity, '
              'dedicated no-fallback probes, and reusable polling', flush=True)


def empty():
    assert {name for name in os.listdir('/sys/class/net')} == {'lo'}, 'requires --network none'
    with subprocess.Popen(['wattline', '--config', '/etc/wattline/config.json'],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as app:
        try:
            for _ in range(80):
                try:
                    with urlopen('http://127.0.0.1:8090/api/snapshot', timeout=1) as response:
                        assert json.load(response)['machines'] == []
                        break
                except URLError:
                    if app.poll() is not None:
                        raise RuntimeError('empty fixture app exited')
                    time.sleep(0.05)
            else:
                raise RuntimeError('empty fixture app did not become ready')
            data = Path('/var/lib/wattline/data')
            assert (data / 'ssh/id_ed25519').stat().st_mode & 0o777 == 0o600
            print(hashlib.sha256((data / 'ssh/id_ed25519.pub').read_bytes()).hexdigest())
        finally:
            app.terminate()


if __name__ == '__main__':
    if sys.argv[1] == 'seed':
        seed()
    elif sys.argv[1] == 'exercise':
        exercise(Path(sys.argv[2]))
    elif sys.argv[1] == 'empty':
        empty()
    elif sys.argv[1] == 'client':
        asyncio.run(client(sys.argv[2], Path(sys.argv[3])))
