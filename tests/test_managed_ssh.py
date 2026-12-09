import asyncio
import base64
import json
import os
from pathlib import Path
import sqlite3
import stat

import pytest
from fastapi.testclient import TestClient

from wattline.app import create_app
from wattline.collector import Collector
from wattline.config import Config, Machine
from wattline.managed_ssh import EnrollmentError, HostKey, ManagedSSH
from wattline.service import Monitor
from wattline.transport import PollingSSH, isolated_env, open_poll_session, verify_poll_auth, TransportError


HOST = 'monitor.example.test'
USER = 'fixture'
SECRET = '  fixture synthetic password  '
HOST_ID = 'a' * 32


def fixture_key(n=1, host=HOST):
    label = b'ssh-ed25519'
    blob = len(label).to_bytes(4, 'big') + label + b'\0\0\0\x20' + bytes([n]) * 32
    return HostKey.parse(host, label.decode(), base64.b64encode(blob).decode())


async def test_initialize_reuses_pair_and_does_not_replace_unsafe_key(tmp_path):
    data = tmp_path / 'data with spaces'
    managed = ManagedSSH(data)
    await managed.initialize()
    private = managed.private.read_bytes()
    public = managed.public.read_bytes()
    assert stat.S_IMODE(managed.directory.stat().st_mode) == 0o700
    assert stat.S_IMODE(managed.private.stat().st_mode) == 0o600
    assert stat.S_IMODE(managed.public.stat().st_mode) == 0o644
    same = ManagedSSH(data)
    await same.initialize()
    assert same.private.read_bytes() == private
    assert same.public.read_bytes() == public
    same.private.chmod(0o644)
    with pytest.raises(OSError):
        await ManagedSSH(data).initialize()
    same.private.chmod(0o600)
    same.public.unlink()
    with pytest.raises(OSError):
        await ManagedSSH(data).initialize()
    assert same.private.read_bytes() == private
    assert not same.public.exists()


async def test_preflight_binding_confirmation_capacity_and_trust(tmp_path):
    now = 5
    observed = [fixture_key()]

    async def scan(argv, **kwargs):
        assert argv[:5] == ['ssh-keyscan', '-T', '1', '-t', 'ed25519,ecdsa,rsa']
        return 0, ''.join(key.line for key in observed).encode(), b''

    managed = ManagedSSH(tmp_path, clock=lambda: now)
    await managed.initialize()
    managed.run = scan

    async def token():
        result = await managed.preflight(HOST, USER, 1)
        assert result['fingerprint'] == observed[0].fingerprint
        return result['host_key_token']

    first = await token()
    for _ in range(64):
        latest = await token()
    assert len(managed.tokens) == 64
    with pytest.raises(EnrollmentError, match='confirmation_expired'):
        managed.consume(first, HOST, USER, True)
    with pytest.raises(EnrollmentError, match='confirmation_expired'):
        managed.consume(latest, HOST, 'other', True)
    with pytest.raises(EnrollmentError, match='confirmation_required'):
        managed.consume(await token(), HOST, USER, False)
    t = await token()
    now += 300
    with pytest.raises(EnrollmentError, match='confirmation_expired'):
        managed.consume(t, HOST, USER, True)
    t = await token()
    assert managed.consume(t, HOST, USER, True) == observed[0]
    with pytest.raises(EnrollmentError, match='confirmation_expired'):
        managed.consume(t, HOST, USER, True)

    assert managed.remember(observed[0]) == ''
    assert managed.remember(observed[0]) is None
    t = await token()
    assert managed.consume(t, HOST, USER, False) == observed[0]
    observed[:] = [fixture_key(2)]
    with pytest.raises(EnrollmentError, match='host_changed'):
        await token()
    assert managed.read_trust() == fixture_key().line


@pytest.fixture
def harness(tmp_path, monkeypatch):
    config = Config(data_dir=tmp_path / 'data with spaces')
    key = fixture_key()
    state = {'failure':None, 'run':[], 'install':[], 'worker_data':[]}
    monkeypatch.setenv('SSH_AUTH_SOCK', '/fixture/foreign-agent')

    async def commands(argv, **kwargs):
        assert 'SSH_AUTH_SOCK' not in kwargs['env']
        if argv[0] == 'ssh-keyscan':
            return (1, b'', b'') if state['failure'] == 'unreachable' else (0, key.line.encode(), b'')
        if argv == ['ssh', '-V']:
            return 0, b'', b'OpenSSH_9.2p1 fixture'
        state['install'].append((argv, kwargs))
        assert argv[0] == 'ssh-copy-id'
        assert SECRET not in repr((argv, kwargs))
        folder = Path(kwargs['env']['HOME'])
        assert argv[1:5] == ['-i', str(folder / 'identity.pub'), '-F', '/dev/null']
        assert (folder / 'identity.pub').readlink() == monitor.managed_ssh.public
        assert (folder / 'identity').readlink() == monitor.managed_ssh.private
        assert 'StrictHostKeyChecking=yes' in argv and 'IdentityFile=none' in argv
        assert (folder / 'host-key').read_text() == key.line
        assert stat.S_IMODE((folder / 'ask').stat().st_mode) == 0o600
        assert (folder / '.ssh').is_dir()
        socket = kwargs['env']['WATTLINE_ASKPASS_SOCKET']
        if state['failure'] == 'host_changed':
            return 1, b'', b'Host key verification failed'
        if state['failure'] == 'no_password':
            return 1, b'', b'Permission denied (publickey).'
        reader, writer = await asyncio.open_unix_connection(socket)
        assert (await reader.read()).decode() == SECRET
        writer.close()
        await writer.wait_closed()
        with pytest.raises(FileNotFoundError):
            await asyncio.open_unix_connection(socket)
        if state['failure'] == 'login':
            return 1, b'', f'Permission denied ({SECRET})'.encode()
        if state['failure'] == 'install':
            return 1, b'', f'Authenticated to fixture using "password".\n{SECRET}'.encode()
        return 0, b'', b''

    async def probes(argv, payload, timeout):
        state['run'].append(argv)
        worker = json.loads(payload)
        state['worker_data'].append(worker)
        assert argv[:5] == ['ssh', '-F', '/dev/null', '-i', str(monitor.managed_ssh.private)]
        assert '-oIdentitiesOnly=yes' in argv
        assert '-oIdentityAgent=none' in argv
        assert '-oPasswordAuthentication=no' in argv
        assert '-oKbdInteractiveAuthentication=no' in argv
        assert '-oControlPath=none' in argv
        if state['failure'] == 'key':
            return 255, b'', b''
        if state['failure'] == 'other_auth':
            method = 'none'
        else:
            method = 'publickey'
        stderr = (f'debug1: Server host key: ssh-ed25519 {key.fingerprint}\n'
                  f'Authenticated to fixture using "{method}".\n').encode()
        data = {'host_id':HOST_ID, 'boot_id':'fixture-boot'}
        if worker.get('checks') and state['failure'] != 'no_metrics':
            data['cpu_count'] = 8
        if worker.get('checks') and state['failure'] == 'wrong_identity':
            data['host_id'] = 'b' * 32
        return 0, json.dumps({'data':data}).encode(), stderr

    # Tests use the actual keygen and a transport double; no remote destinations.
    collector = Collector(config, run=probes)
    monitor = Monitor(config, collector)
    # Tool presence is exercised against real binaries by the container smoke.
    monkeypatch.setattr('wattline.managed_ssh.shutil.which', lambda _: '/fixture/ssh-copy-id')
    with TestClient(create_app(config, monitor=monitor), base_url='http://127.0.0.1') as client:
        monitor.managed_ssh.run = commands
        yield client, monitor, state


def preflight(client):
    return client.post('/api/machines/managed-ssh/host-key', json={'host':HOST, 'ssh_user':USER})


def submit(client, token, **changes):
    body = {'host':HOST, 'ssh_user':USER, 'host_key_token':token, 'confirmed':True,
            'password':SECRET, 'hardware_kind':'cpu', 'enabled':False, 'checks':[]}
    return client.post('/api/machines/managed-ssh', json=body | changes)


def test_managed_success_with_checks_disabled_and_local_removal(harness):
    client, monitor, state = harness
    response = submit(client, preflight(client).json()['host_key_token'])
    assert response.status_code == 201, response.text
    node = response.json()
    assert node['ssh_auth_mode'] == 'managed'
    assert node['enabled'] is False and node['checks'] == []
    assert state['worker_data'][1]['checks'] == ['cpu', 'memory', 'system']
    stored = monitor.history.machine_settings()
    assert json.loads(stored[0][1])['ssh_auth_mode'] == 'managed'
    assert SECRET not in repr(stored)
    assert all(SECRET.encode() not in file.read_bytes() for file in monitor.config.data_dir.rglob('*') if file.is_file())
    trust = monitor.managed_ssh.trust.read_bytes()
    assert stat.S_IMODE(monitor.managed_ssh.trust.stat().st_mode) == 0o600
    before = list(state['run'])
    assert client.delete('/api/machines/'+node['id']).status_code in (415, 422)
    assert client.request('DELETE', '/api/machines/'+node['id'], json={'confirm':True}).status_code == 200
    assert state['run'] == before
    assert monitor.managed_ssh.trust.read_bytes() == trust
    assert not monitor.history.machine_settings()
    assert preflight(client).json()['trusted']


@pytest.mark.parametrize('failure, code, residual', [
    ('host_changed', 'host_changed', False),
    ('no_password', 'login_unavailable', False),
    ('login', 'login_rejected', False),
    ('install', 'install', True),
    ('key', 'key_login', True),
    ('other_auth', 'key_login', True),
    ('no_metrics', 'sample', True),
    ('wrong_identity', 'sample', True),
])
def test_managed_failure_never_registers_or_exposes_password(harness, failure, code, residual, caplog):
    client, monitor, state = harness
    state['failure'] = failure
    response = submit(client, preflight(client).json()['host_key_token'])
    assert response.status_code in (409, 502), response.text
    assert response.json()['detail'] == dict(code='managed_ssh_'+code, may_leave_key=residual,
                                             local_trust_may_remain=False)
    assert SECRET not in response.text + caplog.text
    assert not monitor.machines and not monitor.history.machine_settings()
    assert not monitor.managed_ssh.trust.exists()
    folder = Path(state['install'][0][1]['env']['HOME'])
    assert not folder.exists()


def test_preflight_scope_and_validation_redaction(harness):
    client, monitor, state = harness
    denied = client.post('/api/machines/managed-ssh/host-key',
                         headers={'Sec-Fetch-Site':'cross-site'}, json={'host':HOST, 'ssh_user':USER})
    assert denied.status_code == 403
    state['failure'] = 'unreachable'
    assert preflight(client).status_code == 502
    state['failure'] = None
    response = submit(client, preflight(client).json()['host_key_token'], host='-bad', password=[SECRET])
    assert response.status_code == 422
    assert response.json() == {'detail':{'code':'managed_ssh_invalid'}}
    assert SECRET not in response.text
    assert not state['install']
    unconfirmed = submit(client, preflight(client).json()['host_key_token'], confirmed=False)
    assert unconfirmed.json()['detail']['code'] == 'managed_ssh_confirmation_required'
    assert not state['install']


@pytest.mark.parametrize('failure', ['trust', 'sqlite', 'sqlite_and_rollback', 'existing_trust'])
def test_storage_error_reporting_and_local_rollback(harness, monkeypatch, failure):
    client, monitor, state = harness
    original = monitor.managed_ssh.replace_trust
    if failure == 'existing_trust':
        monitor.managed_ssh.remember(fixture_key())

    def replace(content):
        if failure == 'trust' or failure == 'sqlite_and_rollback' and not content:
            raise OSError('synthetic trust persistence failure')
        return original(content)

    def failing_save(*args):
        raise sqlite3.OperationalError('synthetic write failure')

    monkeypatch.setattr(monitor.managed_ssh, 'replace_trust', replace)
    monkeypatch.setattr(monitor.history, 'save_machine', failing_save)
    response = submit(client, preflight(client).json()['host_key_token'])
    assert response.status_code == 503
    assert response.json()['detail'] == dict(code='managed_ssh_save', may_leave_key=True,
        local_trust_may_remain=failure == 'sqlite_and_rollback')
    assert not monitor.machines and not monitor.history.machine_settings()
    expected = fixture_key().line if failure in ('sqlite_and_rollback', 'existing_trust') else ''
    assert monitor.managed_ssh.read_trust() == expected


async def test_scheduled_transport_requires_authenticated_session_and_never_uses_agent(tmp_path, monkeypatch):
    managed = ManagedSSH(tmp_path)
    await managed.initialize()
    managed.remember(fixture_key())
    transcript = []
    real_exec = asyncio.create_subprocess_exec

    async def process(*argv, **kwargs):
        if argv[0] != 'ssh':
            return await real_exec(*argv, **kwargs)
        transcript.append((argv, kwargs['env']))
        return await real_exec(
            os.sys.executable, '-c',
            'import json,sys\n'
            'print(\'Authenticated to fixture using "publickey".\', file=sys.stderr, flush=True)\n'
            'for row in sys.stdin:\n'
            ' seq,_=json.loads(row)\n'
            ' print(json.dumps([seq,0,{"data":{"host_id":"' + HOST_ID + '","boot_id":"fixture"}}]),flush=True)\n',
            **kwargs)
    monkeypatch.setenv('SSH_AUTH_SOCK', '/fixture/foreign-agent')
    monkeypatch.setattr(asyncio, 'create_subprocess_exec', process)
    collector = Collector(Config(data_dir=tmp_path), managed_ssh=managed)
    machine = Machine(id='example', mode='ssh', ssh_alias=HOST, ssh_user=USER, expected_host_id=HOST_ID,
                      ssh_auth_mode='managed')
    polling = PollingSSH(open_poll_session)
    try:
        for _ in range(2):
            assert (await collector(machine, polling_ssh=polling))['host_id'] == HOST_ID
        assert polling.sequence == 2
        assert len(transcript) == 1
        argv, env = transcript[0]
        assert '-oIdentityAgent=none' in argv
        assert str(managed.private) in argv
        assert '--monitor-session' in argv[-1]
        assert 'SSH_AUTH_SOCK' not in env and env == isolated_env()
    finally:
        await polling.retire()
    stream = asyncio.StreamReader()
    stream.feed_data(b'Authenticated to fixture using "none".\n')
    stream.feed_eof()
    with pytest.raises(TransportError):
        await verify_poll_auth(stream)
