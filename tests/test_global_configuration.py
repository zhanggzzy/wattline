from legacy_fixture import drop_post_v13_fixture_tables

from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
from threading import Barrier

from fastapi.testclient import TestClient
import pytest

from wattline.app import create_app
from wattline.config import Config
from wattline.history import History
from wattline.history_schema import SCHEMA_VERSION


CONFIGURATION = '/api/configuration'
REUSE = 'ssh_poll_reuse_configuration'
REVISION = 'configuration_revision'
IDLE = 'idle_memory_configuration'


def client_for(config):
    return TestClient(create_app(config), base_url='http://127.0.0.1')


def snapshot(client):
    return client.get('/api/snapshot').raise_for_status().json()


def policy(override, effective, source):
    return {'override':override, 'effective':effective, 'source':{'scope':source, 'ids':[]}}


@pytest.mark.parametrize('configured', [None, True, False])
def test_ssh_override_precedence_and_persistence_with_v12_data(tmp_path, configured):
    config_path = tmp_path/'config.json'
    raw = {'data_dir': 'data'}
    if configured is not None:
        raw['ssh_poll_reuse'] = configured
    config_path.write_text(json.dumps(raw))
    config = Config.read(config_path)
    history = History(config.data_dir)
    try:
        history.prepare()
        with history.connect() as db:
            db.execute('ALTER TABLE global_configuration DROP COLUMN ssh_poll_reuse')
            db.execute('UPDATE global_configuration SET idle_memory_tolerance_mib=384 WHERE id=1')
            drop_post_v13_fixture_tables(db)
            db.execute('PRAGMA user_version=12')
    finally:
        history.close()

    default = configured if configured is not None else True
    inherited = policy(None, default, 'default' if configured is None else 'file')
    with client_for(config) as client:
        before = snapshot(client)
        assert before[REUSE] == inherited
        assert before[IDLE] == policy(384, 384, 'global')
        changed = client.put(CONFIGURATION, json={'ssh_poll_reuse':not default, REVISION:before[REVISION]})
        assert changed.raise_for_status().json()[REUSE] == policy(not default, not default, 'global')
        legacy = client.put(CONFIGURATION, json={'idle_memory_tolerance_mib':512}).raise_for_status().json()
        assert legacy == policy(512, 512, 'global')
        after = snapshot(client)
        assert after[REUSE] == policy(not default, not default, 'global')
        assert after[IDLE] == legacy
        assert after[REVISION] != before[REVISION]

    with history.connect(read=True) as db:
        assert db.execute('PRAGMA user_version').fetchone() == (SCHEMA_VERSION,)
        assert db.execute('SELECT idle_memory_tolerance_mib, ssh_poll_reuse FROM global_configuration').fetchone() == (
            512, int(not default))

    with client_for(config) as client:
        restarted = snapshot(client)
        assert restarted[REUSE] == after[REUSE] and restarted[IDLE] == after[IDLE]
        assert client.put(CONFIGURATION, json={'ssh_poll_reuse':None, REVISION:after[REVISION]}).status_code == 409
        cleared = client.put(CONFIGURATION, json={'ssh_poll_reuse':None, REVISION:restarted[REVISION]})
        assert cleared.raise_for_status().json()[REUSE] == inherited

    with client_for(config) as client:
        assert snapshot(client)[REUSE] == inherited
        assert snapshot(client)[IDLE] == policy(512, 512, 'global')


def test_global_configuration_conflicts_and_transaction_failure(tmp_path):
    config = Config(data_dir=tmp_path)
    with client_for(config) as client:
        initial = snapshot(client)
        for invalid in ({}, {REVISION:initial[REVISION]}, {'ssh_poll_reuse':1}, {'ssh_poll_reuse':'false'}):
            assert client.put(CONFIGURATION, json=invalid).status_code == 422
        assert client.put(CONFIGURATION, content='{"ssh_poll_reuse":NaN}',
                          headers={'Content-Type':'application/json'}).status_code == 422

        ready = Barrier(2, timeout=3)

        def save(body):
            ready.wait()
            return client.put(CONFIGURATION, json={**body, REVISION:initial[REVISION]})

        with ThreadPoolExecutor(max_workers=2) as pool:
            ssh = pool.submit(save, {'ssh_poll_reuse':False})
            idle = pool.submit(save, {'idle_memory_tolerance_mib':480})
            ssh, idle = ssh.result(), idle.result()
        assert sorted((ssh.status_code, idle.status_code)) == [200, 409]
        before = snapshot(client)
        assert before[REUSE]['override'] is (False if ssh.is_success else None)
        assert before[IDLE]['override'] == (480 if idle.is_success else None)

        with sqlite3.connect(tmp_path/'metrics.sqlite3') as db:
            db.execute("""CREATE TRIGGER reject_ssh_configuration BEFORE UPDATE OF ssh_poll_reuse ON global_configuration
                          BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END""")
        failed = client.put(CONFIGURATION, json={REVISION:before[REVISION],
                             'ssh_poll_reuse':True, 'idle_memory_tolerance_mib':600})
        assert failed.status_code == 503
        after = snapshot(client)
        assert all(after[field] == before[field] for field in (IDLE, REUSE, REVISION))
        with sqlite3.connect(tmp_path/'metrics.sqlite3') as db:
            saved = db.execute('SELECT idle_memory_tolerance_mib, ssh_poll_reuse FROM global_configuration').fetchone()
        assert saved == (before[IDLE]['override'], before[REUSE]['override'])
