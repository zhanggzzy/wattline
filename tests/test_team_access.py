import json
import sqlite3

from fastapi.testclient import TestClient
import pytest

from wattline.app import create_app
from wattline.config import Config, Machine, MachineRegistration
from wattline.history import History
from wattline.service import Monitor
from wattline.ssh_evidence import read_events

NOW = 1_790_000_000_000
HOST = 'a'*32
BOOT = '00000000-0000-4000-8000-000000000001'
DOMAIN = 'wattline.fixture.ts.net'
ORIGIN = 'https://' + DOMAIN


def team_config(path):
    return Config(data_dir=path, server={'host': DOMAIN}, machines=[
        Machine(id='node', mode='ssh', ssh_alias='node.invalid', expected_host_id=HOST, enabled=False),
    ])


def test_private_server_admits_equal_browser_clients_but_isolates_archive(tmp_path):
    app = create_app(team_config(tmp_path))
    headers = {'x-forwarded-proto': 'https'}
    kwargs = dict(headers=headers, base_url=ORIGIN, client=('127.0.0.1', 22222))
    second = TestClient(app, **kwargs)
    with TestClient(app, **kwargs) as first:
        assert first.get('/').status_code == second.get('/api/snapshot').status_code == 200
        ids = []
        for client, name in ((first,'First'),(second,'Second')):
            assert client.post('/api/people', json={'name': name}).status_code == 403
            ids.append(client.post('/api/people', headers={'origin':ORIGIN}, json={'name':name}).json()['id'])
        saved = second.put('/api/machines/node/assignees', headers={'origin': ORIGIN}, json={'person_ids':ids})
        assert saved.json()['assignment_mode'] == 'legacy'
        assert first.put('/api/machines/node/assignees', headers={'origin':'https://other.invalid'},
                         json={'person_ids':[]}).status_code == 403
        assert len(first.get('/api/snapshot').json()['machines'][0]['assigned_users']) == 2
        assert first.get('/', headers={'tailscale-funnel-request':'?1'}).status_code == 403
        assert first.get('/', headers={'host':'other.invalid'}).status_code == 400
        assert first.get('/', headers={'x-forwarded-proto':'http'}).status_code == 403
        assert TestClient(app, base_url=ORIGIN, headers=headers).get('/').status_code == 403
        archive = '/api/machines/node/archive-analysis'
        response = first.post(archive, headers={'origin': ORIGIN}, json={})
        cookie = response.headers['set-cookie']
        assert response.status_code == 200 and cookie.startswith('__Host-wattline-archive=')
        assert all(value in cookie for value in ('HttpOnly', 'Secure', 'Path=/', 'SameSite=strict'))
        assert 'Domain=' not in cookie
        assert first.get(archive).status_code == 200
        assert second.get(archive).status_code == 404


def test_registration_validation_keeps_old_and_new_payloads():
    assert MachineRegistration(host='demo.invalid', person_id=3).assignment_ids == (3,)
    assert MachineRegistration(host='demo.invalid', person_ids=[3,4]).assignment_ids == (3,4)
    for fields in ({'person_ids':[3,3]},{'person_id':3,'person_ids':[]},{'shared':True,'person_ids':[3]}):
        with pytest.raises(ValueError):
            MachineRegistration(host='demo.invalid', **fields)


@pytest.mark.parametrize('damage', [
    'CREATE TABLE machine_claims(id INTEGER)', 'DROP TABLE feishu_seen',
    'DROP INDEX feishu_delivery_due',
])
def test_incompatible_database_prevents_app_start(tmp_path, damage):
    config = team_config(tmp_path)
    history = History(tmp_path)
    history.prepare()
    try:
        with history.connect() as db:
            db.execute(damage)
    finally:
        history.close()
    with pytest.raises(sqlite3.DatabaseError), TestClient(create_app(config)):
        pytest.fail('The application started using an incompatible database')


def test_normalized_evidence_is_bounded_and_read_only(tmp_path):
    path = tmp_path/'normalized.json'
    feed = {'host_id': HOST, 'boot_id': BOOT, 'at': NOW,
            'events':[{'account':'fixture','kind':'login','at':NOW - 1}]}

    def load():
        return read_events(path, HOST, BOOT, NOW, 900_000)

    path.write_text(json.dumps(feed))
    path.chmod(0o600)
    assert load() == {'state':'observed','events':feed['events']}
    for malformed in ({**feed,'source_ip':'192.0.2.1'}, {**feed,'events':feed['events']*25},
                      {**feed,'boot_id':'f'+BOOT[1:]}, {**feed,'at':NOW-1_000_000}):
        path.write_text(json.dumps(malformed))
        assert load() == {'state':'unavailable'}
    path.write_text(json.dumps({**feed,'events':[]}))
    assert load() == {'state':'empty','events':[]}
    path.chmod(0o644)
    assert load() == {'state':'unavailable'}
    path.rename(tmp_path/'real')
    path.symlink_to(tmp_path/'real')
    assert load() == {'state':'unavailable'}
