import json
from pathlib import Path
import socket
import stat

from pydantic import ValidationError
import pytest

from wattline import transport
from wattline.collector import Collector
from wattline.config import Config, Machine


HOST_ID = 'a' * 32
HOST_KEY = 'SHA256:' + 'A' * 43


def test_reuse_defaults_on_for_an_existing_config_file(tmp_path):
    path = tmp_path/'config.json'
    old = {'data_dir': './data', 'machines': [
        dict(id='linux', mode='ssh', ssh_alias='example', expected_host_id=HOST_ID),
    ]}
    path.write_text(json.dumps(old))
    assert Config.read(path).ssh_poll_reuse
    path.write_text(json.dumps(dict(old, ssh_poll_reuse=False)))
    assert not Config.read(path).ssh_poll_reuse
    path.write_text(json.dumps(dict(old, ssh_poll_reuse='false')))
    with pytest.raises(ValidationError):
        Config.read(path)


async def test_only_eligible_scheduled_probes_use_private_options(tmp_path):
    calls = []

    async def run(argv, payload, timeout):
        calls.append(argv)
        assert json.loads(payload)['mode'] == 'ssh'
        stderr = f'debug1: Server host key: ssh-ed25519 {HOST_KEY}\nAuthenticated to example\n'.encode()
        return 0, json.dumps({'data': {'host_id': HOST_ID, 'boot_id': 'boot'}}).encode(), stderr

    config = Config(data_dir=tmp_path)
    collector = Collector(config, run)
    opted_out = Collector(config.model_copy(update={'ssh_poll_reuse': False}), run)
    machine = Machine(id='linux', mode='ssh', ssh_alias='example', ssh_user='fixture',
                      expected_host_id=HOST_ID)
    options = ['-oControlMaster=auto', '-S', '/tmp/private/%C']
    await collector(machine, polling_ssh_options=options)
    await collector(machine, ssh_host_key=HOST_KEY, polling_ssh_options=options)
    await opted_out(machine, polling_ssh_options=options)
    await collector.identify(machine.ssh_alias, machine.ssh_user, machine.connect_timeout)
    default, pinned, disabled, identity = calls
    assert default[-5:-2] == options and default[1:3] == ['-l', 'fixture']
    for argv in (pinned, disabled, identity):
        assert '-oControlMaster=no' in argv and '-oControlPath=none' in argv and '-S' not in argv
    for argv in calls:
        assert '-oStrictHostKeyChecking=yes' in argv and '-oPreferredAuthentications=publickey' in argv


async def test_private_directories_renew_and_close_owned_sockets(monkeypatch):
    calls = []

    async def run(argv, payload, timeout):
        calls.append((argv, payload, timeout))
        return 0, b'', b''

    monkeypatch.setattr(transport, 'SSH_POLL_RENEW_SECONDS', 0)
    first, other = transport.PollingSSH(run), transport.PollingSSH(run)
    try:
        first_options, other_options = await first.options(), await other.options()
        assert '-oControlPersist=30' in first_options
        first_dir = Path(first_options[-1]).parent
        other_dir = Path(other_options[-1]).parent
        assert first_dir != other_dir
        assert stat.S_IMODE(first_dir.stat().st_mode) == 0o700
        assert first_options[-1].endswith('/%C')
        with socket.socket(socket.AF_UNIX) as server:
            owned = first_dir/'socket'
            server.bind(str(owned))
            (first_dir/'ordinary-file').touch()
            renewed = Path((await first.options())[-1]).parent
        assert calls == [(['ssh', '-F', '/dev/null', '-S', str(owned), '-O', 'exit', 'localhost'], b'', 1)]
        assert renewed != first_dir
        assert not first_dir.exists() and other_dir.is_dir()
    finally:
        await first.close()
        await other.close()


async def test_unavailable_private_directory_explicitly_disables_multiplexing(monkeypatch):
    def unavailable(**kwargs):
        raise PermissionError('fixture')

    async def unexpected(*args):
        pytest.fail('No control message expected for a sampler without a private directory')

    monkeypatch.setattr(transport, 'TemporaryDirectory', unavailable)
    polling = transport.PollingSSH(unexpected)
    assert await polling.options() == ('-oControlMaster=no', '-oControlPath=none')
    await polling.close()
