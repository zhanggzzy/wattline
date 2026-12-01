import asyncio
from contextlib import asynccontextmanager
import json
import sys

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


async def test_only_eligible_scheduled_probes_use_the_session(tmp_path):
    calls = []
    live = []
    sample = {'data': {'host_id': HOST_ID, 'boot_id': 'boot'}}

    async def run(argv, payload, timeout):
        calls.append(argv)
        assert json.loads(payload)['mode'] == 'ssh'
        stderr = f'debug1: Server host key: ssh-ed25519 {HOST_KEY}\nAuthenticated to example\n'.encode()
        return 0, json.dumps(sample).encode(), stderr

    class Session:
        async def request(self, argv, options, timeout):
            live.append(argv)
            assert options['mode'] == 'ssh'
            return 0, sample

    config = Config(data_dir=tmp_path)
    collector = Collector(config, run)
    assert collector.open_session is None
    machine = Machine(id='linux', mode='ssh', ssh_alias='example', ssh_user='fixture',
                      expected_host_id=HOST_ID)
    session = Session()
    await collector(machine, polling_ssh=session)
    await collector(machine, ssh_host_key=HOST_KEY, polling_ssh=session)
    await collector(machine)
    await collector.identify(machine.ssh_alias, machine.ssh_user, machine.connect_timeout)
    default, = live
    pinned, disabled, identity = calls
    assert '--monitor-session' in default[-1] and default[1:3] == ['-l', 'fixture']
    for argv in (pinned, disabled, identity):
        assert '--monitor-session' not in argv[-1].splitlines()[-1]
    for argv in [*live, *calls]:
        assert '-oControlMaster=no' in argv and '-oControlPath=none' in argv and '-S' not in argv
        assert '-oStrictHostKeyChecking=yes' in argv and '-oPreferredAuthentications=publickey' in argv


async def test_session_serial_frames_rotate_at_boundary_and_close_when_idle(monkeypatch):
    processes = []

    @asynccontextmanager
    async def worker(_argv):
        script = """import json, sys
for line in sys.stdin:
    sequence, options = json.loads(line)
    print(json.dumps([sequence, 0, options]), flush=True)
"""
        async with transport.open_poll_session([sys.executable, '-c', script]) as (process, stdout):
            processes.append(process)
            yield process, stdout

    monkeypatch.setattr(transport, 'POLL_IDLE_SECONDS', 0.05)
    polling = transport.PollingSSH(worker)
    try:
        for options in ({'value': 'one\nline'}, {'value': 'two'}):
            await polling.expire()
            assert await polling.request([], options, 2) == (0, options)
        assert len(processes) == 1 and polling.sequence == 2
        polling.renew_at = asyncio.get_running_loop().time()
        await polling.expire()
        assert polling.process is None and processes[0].returncode == 0
        assert await polling.request([], {}, 2) == (0, {})
        assert polling.sequence == 1 and len(processes) == 2
        assert await asyncio.wait_for(processes[-1].wait(), 2) == 0
        await polling.expire()
        assert polling.process is None
    finally:
        await polling.retire()


@pytest.mark.parametrize('script,error', [
    ('print("[true,0,{}]")', transport.TransportError),
    ('print("[2,0,{}]")', transport.TransportError),
    ('print("partial", end="")', transport.TransportError),
    ('print("x" * (2 * 1024 * 1024))', transport.TransportError),
    ('pass', BrokenPipeError),
    ('import time; time.sleep(10)', TimeoutError),
])
async def test_session_rejects_invalid_responses_and_reaps_process(script, error):
    polling = transport.PollingSSH(transport.open_poll_session)
    try:
        with pytest.raises(error):
            await polling.request([sys.executable, '-c', 'import sys; sys.stdin.readline(); ' + script],
                                  {}, 0.5)
    finally:
        process = polling.process
        await polling.close()
    assert process.returncode is not None


async def test_session_bounds_requests():
    polling = transport.PollingSSH(transport.open_poll_session)
    try:
        with pytest.raises(transport.TransportError, match='请求超过上限'):
            await polling.request([sys.executable, '-c', 'import sys; assert not sys.stdin.buffer.read()'],
                                  {'value': 'x' * transport.POLL_REQUEST_LIMIT}, 2)
    finally:
        process = polling.process
        await polling.close()
    assert process.returncode == 0
