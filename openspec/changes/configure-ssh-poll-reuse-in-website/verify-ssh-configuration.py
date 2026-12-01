"""Verify live policy changes using the archived AN-258 loopback OpenSSH fixture."""
import asyncio
import json
from pathlib import Path
import runpy
import sqlite3
import tempfile
from types import SimpleNamespace

from wattline.collector import Collector
from wattline.config import Config, GlobalConfiguration, Machine
from wattline.service import Monitor
from wattline.transport import command


changes = Path(__file__).resolve().parent.parent
archive = changes if changes.name == 'archive' else changes/'archive'
fixture = SimpleNamespace(**runpy.run_path(str(archive/'2026-12-01-reuse-linux-poll-ssh/verify-ssh-polling.py')))
INTERVAL = 2


async def wait_until(check):
    async with asyncio.timeout(INTERVAL + 5):
        while not (result := check()):
            await asyncio.sleep(0.02)
    return result


async def verify(root):
    sockets = []
    hold = root/'hold'
    script = root/'probe.sh'
    record_session, rest = script.read_text().split('\nif ', 1)
    script.write_text(record_session + f'\nwhile [ -e {hold} ]; do sleep 0.05; done\nif ' + rest)

    def ports():
        return fixture.ports(root)

    def ssh_log():
        return (root/'sshd.log').read_text()

    async def ssh(argv, payload, timeout):
        if '-O' in argv:
            return await command(argv, payload, timeout)
        result = await command([argv[0], '-F', str(root/'ssh_config'), *argv[1:]], payload, timeout)
        if result[0] == 0 and '-S' in argv:
            directory = Path(argv[argv.index('-S')+1]).parent
            sockets.append(next(path for path in directory.iterdir() if path.is_socket()))
        return result

    machine = Machine(id=fixture.TARGET, ssh_alias=fixture.TARGET, mode='ssh', expected_host_id=fixture.HOST_ID,
                      require_gpu=False, host_proc=root/'proc', host_machine_id=root/'machine-id')
    config_path = root/'wattline.json'
    raw = {'data_dir':'data', 'machines':[machine.model_dump(mode='json', exclude_unset=True)],
           'ssh_poll_reuse':True, 'interval_seconds':INTERVAL, 'timeout_seconds':5, 'gpu_timeout_seconds':0.5}
    config_path.write_text(json.dumps(raw))

    async def next_sample(service, previous=None):
        def ready():
            sampler = service.samplers[machine.id]
            if sampler.done():
                sampler.result()
                raise AssertionError('isolated sampler stopped')
            latest = service.latest.get(machine.id)
            return latest if latest is not previous else None

        sample = await wait_until(ready)
        fixture.complete(sample)
        if previous is not None:
            assert sample['metrics']['cpu_percent'] == 50
        return sample

    def save(service, reuse):
        return service.configure_global(GlobalConfiguration(
            ssh_poll_reuse=reuse, configuration_revision=service.configuration_revision))

    async def collect_three(service, previous=None):
        start = len(ports())
        login_count = ssh_log().count('Accepted publickey')
        for _ in range(3):
            previous = await next_sample(service, previous)
        return previous, ports()[start:], ssh_log().count('Accepted publickey') - login_count

    async def assert_closed(socket, port):
        assert not socket.parent.exists() and fixture.control(socket, 'check').returncode != 0
        await wait_until(lambda: f'Disconnected from user root 127.0.0.1 port {port}\n' in ssh_log())

    config = Config.read(config_path)
    service = Monitor(config, Collector(config, ssh))
    await service.start()
    try:
        sampler = service.samplers[machine.id]
        sample, repeated, logins = await collect_three(service)
        master = sockets[-1]
        assert repeated == [repeated[0]] * 3 and logins == 1
        print(f'JSON true: 3 full samples, ports={repeated}, logins={logins}', flush=True)

        with service.history.connect() as db:
            db.execute("""CREATE TRIGGER reject_live_override BEFORE UPDATE OF ssh_poll_reuse ON global_configuration
                          BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END""")
        revision = service.configuration_revision
        try:
            await save(service, False)
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError('fixture write unexpectedly succeeded')
        assert service.configuration_revision == revision
        assert service.ssh_poll_reuse_configuration()['effective'] is True
        assert fixture.control(master, 'check').returncode == 0
        with service.history.connect() as db:
            db.execute('DROP TRIGGER reject_live_override')

        hold.touch()
        disabling = None
        try:
            await wait_until(lambda: len(ports()) == 4)
            assert ports()[-1] == repeated[0] and service.latest[machine.id] is sample
            disabling = asyncio.create_task(save(service, False))
            await wait_until(lambda: service.ssh_poll_reuse_configuration()['effective'] is False)
            assert not disabling.done() and fixture.control(master, 'check').returncode == 0
        finally:
            hold.unlink()
            if disabling is not None:
                result = await disabling
        assert result['ssh_poll_reuse_configuration']['override'] is False
        in_flight = await next_sample(service, sample)
        await assert_closed(master, repeated[0])
        _, fresh, logins = await collect_three(service, in_flight)
        assert len(set(fresh)) == 3 and logins == 3 and repeated[0] not in fresh
        assert service.samplers[machine.id] is sampler
        print(f'failed write kept the master; website false drained a live probe and then closed it; '
              f'3 full samples, ports={fresh}, logins={logins}', flush=True)
    finally:
        await service.close()

    config_path.write_text(json.dumps(dict(raw, ssh_poll_reuse=False)))
    config = Config.read(config_path)
    service = Monitor(config, Collector(config, ssh))
    await service.start()
    try:
        assert service.ssh_poll_reuse_configuration()['override'] is False
        sample = await next_sample(service)
        assert service.polling_ssh[machine.id].directory is None
        await save(service, True)
        sample, repeated, logins = await collect_three(service, sample)
        master = sockets[-1]
        assert repeated == [repeated[0]] * 3 and logins == 1
        print(f'website true over JSON false after restart: 3 full samples, ports={repeated}, logins={logins}', flush=True)

        result = await save(service, None)
        assert result['ssh_poll_reuse_configuration'] == {
            'override':None, 'effective':False, 'source':{'scope':'file', 'ids':()}}
        await assert_closed(master, repeated[0])
        _, fresh, logins = await collect_three(service, sample)
        assert len(set(fresh)) == 3 and logins == 3 and repeated[0] not in fresh
        assert not list(root.glob('external-*'))
        print(f'inherit JSON false: master closed, 3 full samples, ports={fresh}, logins={logins}', flush=True)
    finally:
        await service.close()


if __name__ == '__main__':
    print(fixture.run('ssh', '-V').stderr.strip(), flush=True)
    with tempfile.TemporaryDirectory(prefix='wl-config-test-', dir='/root') as temp:
        root = Path(temp)
        fixture.fixture(root)
        with fixture.server(root):
            try:
                asyncio.run(verify(root))
            except Exception:
                print((root/'sshd.log').read_text(), flush=True)
                raise
