from pathlib import Path
import re
import subprocess
import sys
import tomllib
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from wattline import __version__, host_probe, windows
from wattline.app import create_app
from wattline.collector import CollectionError
from wattline.config import Config, Machine
from wattline.network import interface_counters, throughput
from wattline.service import Monitor, metrics_from


def test_product_version_matches_distribution_cli_and_snapshot(tmp_path):
    with (Path(__file__).resolve().parents[1] / 'pyproject.toml').open('rb') as source:
        expected = tomllib.load(source)['project']['version']
    assert re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)', expected)
    assert __version__ == expected
    assert subprocess.check_output([sys.executable, '-c',
        "from importlib.metadata import version; print(version('wattline'))"],
        cwd=tmp_path, text=True).strip() == expected
    assert subprocess.check_output([sys.executable, '-m', 'wattline', '--version'], text=True).strip() == f'Wattline {expected}'
    app = create_app(Config(data_dir=tmp_path))
    with TestClient(app, base_url='http://127.0.0.1') as client:
        assert client.get('/api/snapshot').json()['product_version'] == app.version == expected


def test_system_identity_is_optional_and_unprivileged(tmp_path, monkeypatch):
    monkeypatch.setattr(host_probe.os, 'uname',
                        lambda: SimpleNamespace(nodename='verified-host', machine='aarch64'))
    (tmp_path/'sys_vendor').write_text('Example Vendor\n')
    (tmp_path/'product_name').write_text('To Be Filled By O.E.M.\n')
    expected = {'hostname':'verified-host','cpu_architecture':'aarch64'}
    assert host_probe.read_system_identity(tmp_path) == expected
    (tmp_path/'product_name').write_text('Fixture Chassis\n')
    expected['model'] = 'Example Vendor Fixture Chassis'
    assert host_probe.read_system_identity(tmp_path) == expected
    assert metrics_from({}, None)['system_identity'] == {}
    assert metrics_from({'system_identity':dict(expected, model='bad\nmodel', serial='private')}, None)[
        'system_identity'] == {'hostname':'verified-host','cpu_architecture':'aarch64'}
    wire = windows.metrics({'system_identity':expected}, {'checks':()})
    assert metrics_from(wire, None)['system_identity'] == expected


def test_linux_interface_parser_ignores_loopback_and_never_fabricates_missing_values(tmp_path):
    proc = tmp_path / 'proc'
    (proc/'self/ns').mkdir(parents=True)
    (proc/'self/ns/net').symlink_to('net:[42]')
    (proc/'self/net').mkdir()
    path = proc/'self/net/dev'
    header = 'Inter-| Receive | Transmit\n face |bytes packets errs drop fifo frame compressed multicast |bytes packets errs drop fifo colls carrier compressed\n'
    rows = ' lo: 7 0 0 0 0 0 0 0 8 0 0 0 0 0 0 0\n eth0: 1024 9 0 0 0 0 0 0 2048 8 0 0 0 0 0 0\n'

    def read():
        return host_probe.linux_interface_counters(proc, lambda name: {'eth0':7}[name], lambda:123)

    path.write_text(header + rows)
    assert read() == {'sampled_ns':123, 'namespace':'net:[42]', 'interfaces':{'eth0':[7,1024,2048]}}
    path.write_text(header + rows + 'eth0: malformatted\n')
    assert read() is None
    path.write_text(header + rows.splitlines()[0])
    assert read() is None
    path.unlink()
    assert read() is None


def counters(at, *rows, namespace='net:[42]'):
    return {'sampled_ns':at*10**9, 'namespace':namespace, 'interfaces':dict(rows)}


@pytest.mark.parametrize('changed', [
    counters(2, ('eth0',[10,999,10])),
    counters(2, ('eth0',[1,90,10])),
    counters(2, ('eth0',[1,999,9])),
    counters(2, ('eth1',[1,999,10])),
    counters(2, ('eth0',[1,999,10]), namespace='net:[43]'),
    counters(1, ('eth0',[1,999,10])),
    counters(0, ('eth0',[1,999,10])),
    counters(10, ('eth0',[1,999,10])),
])
def test_network_does_not_bridge_counter_resets_identity_changes_or_invalid_time(changed):
    before = counters(1, ('eth0',[1,100,10]))
    assert throughput(interface_counters(before), interface_counters(changed), 3000) is None


async def test_network_observation_verifies_scope_and_consecutive_samples(tmp_path):
    source = Machine(id='linux', mode='ssh', ssh_alias='linux.invalid', expected_host_id='a'*32)
    peer = Machine(id='peer', mode='ssh', ssh_alias='peer.invalid', expected_host_id='b'*32)
    config = Config(data_dir=tmp_path, machines=(source,peer))
    now = 0
    raw = {'boot_id':'first', 'scope':'host', 'cpu_count':8}

    async def collect(node):
        if raw.get('offline'):
            raise CollectionError('offline','fixture')
        return dict(raw, host_id=node.expected_host_id)

    monitor = Monitor(config, collect, clock=lambda:now)

    async def sample(seconds, network, node=source, **fields):
        nonlocal now
        now = seconds*1000
        raw.update(network_counters=network, **fields)
        checked = await monitor.observe(node)
        monitor.latest[node.id] = checked
        return (checked['metrics'] or {}).get('network_throughput')

    assert await sample(1,counters(1,('eth0',[2,10,100]),('eth1',[3,4,5]))) is None
    assert await sample(3,counters(3,('eth0',[2,50,100]),('eth1',[3,4,15]))) == {
        'sample_seconds':2, 'interfaces':[
            {'name':'eth0', 'rx_bytes_per_second':20, 'tx_bytes_per_second':0},
            {'name':'eth1', 'rx_bytes_per_second':0, 'tx_bytes_per_second':5},
        ]}
    assert 'network_counters' not in monitor.machine_view(source, now)['metrics']
    assert monitor.machine_view(source, now+999_000)['metrics'] is None
    assert await sample(4,counters(4,('eth0',[2,60,100])), peer) is None
    assert await sample(999,counters(999,('eth0',[2,60,100]),('eth1',[3,4,15]))) is None
    assert await sample(1000,None) is None
    assert await sample(1001,counters(1001,('eth0',[2,70,100]))) is None
    assert await sample(1002,counters(1002,('eth0',[2,80,100])), boot_id='restart') is None
    assert await sample(1003,counters(1003,('eth0',[2,90,100])), offline=True) is None
    assert await sample(1004,counters(1004,('eth0',[2,100,100])), offline=False) is None
    assert await sample(1005,counters(1005,('eth0',[2,110,100])), scope='container') is None
    assert await sample(1006,counters(1006,('eth0',[2,120,100])), scope='host') is None
    assert await sample(1007,counters(1007,('eth0',[2,-1,100]))) is None
    assert await sample(1008,counters(1008,('eth0',[2,130,100])),
                        source.model_copy(update={'checks':('cpu',)})) is None
