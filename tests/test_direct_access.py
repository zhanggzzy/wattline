import http.client
from pathlib import Path
import runpy
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from wattline.app import create_app
from wattline.config import Config


IP = '192.0.2.10'
PORT = 18401
ORIGIN = f'http://{IP}:{PORT}'
TEAM_HOST = 'wattline.fixture.ts.net'


@pytest.mark.parametrize(('settings', 'listener'), [
    ({}, '0.0.0.0'),
    ({'bind_host': '127.0.0.1'}, '127.0.0.1'),
    ({'bind_host': IP}, IP),
    ({'bind_host': '2001:0DB8:0::1'}, '2001:db8::1'),
    ({'server': {'host': TEAM_HOST}}, '127.0.0.1'),
    ({'server': {'host': TEAM_HOST}, 'bind_host': '127.0.0.1'}, '127.0.0.1'),
])
def test_effective_listener(tmp_path, settings, listener):
    assert Config(data_dir=tmp_path, **settings).listen_host == listener


@pytest.mark.parametrize('settings', [
    {'bind_host': 'localhost'}, {'bind_host': f'{IP}:{PORT}'},
    {'bind_host': '[::1]'}, {'bind_host': 'fe80::1%eth0'}, {'bind_host': 'ff02::1'},
    {'server': {'host': TEAM_HOST}, 'bind_host': '0.0.0.0'},
    {'server': {'host': TEAM_HOST}, 'bind_host': IP},
    {'server': {'host': TEAM_HOST}, 'bind_host': '::1'},
    {'server': {'host': TEAM_HOST}, 'viewer_password_file': 'password'},
])
def test_incompatible_listeners_fail_at_config_load(tmp_path, settings):
    with pytest.raises(ValueError):
        Config(data_dir=tmp_path, **settings)


def test_direct_host_and_write_guards(tmp_path):
    config = Config(data_dir=tmp_path, port=PORT)
    with TestClient(create_app(config), base_url=ORIGIN) as client:
        assert client.get('/').status_code == 200
        assert client.get('/static/monitor.js').status_code == 200
        for host in ('rebind.invalid', 'localhost.rebind.invalid', f'{IP}.rebind.invalid',
                     f'{IP}:65536', f'{IP}:', f'{IP}@localhost', f'{IP},localhost', '[localhost]', ''):
            assert client.get('/', headers={'Host': host, 'X-Forwarded-Host': IP}).status_code == 400
        assert client.get('/', headers=[('host', IP), ('host', IP)]).status_code == 400
        assert client.get('/', headers={'Host': 'LOCALHOST:18401'}).status_code == 200
        assert client.get('/', headers={'Host': '[2001:db8::1]:18401'}).status_code == 200

        for headers in (
            {'Origin': 'http://rebind.invalid', 'X-Forwarded-Host': 'rebind.invalid'},
            {'Origin': f'https://{IP}:{PORT}', 'X-Forwarded-Proto': 'https', 'X-Forwarded-Port': str(PORT)},
            {'Origin': f'http://{IP}'},
            {'Origin': 'null'},
            {'Origin': ORIGIN, 'Sec-Fetch-Site': 'same-site'},
            {'Sec-Fetch-Site': 'cross-site'},
            [('Origin', ORIGIN), ('Origin', ORIGIN)],
            [('Sec-Fetch-Site', 'same-origin'), ('Sec-Fetch-Site', 'same-origin')],
        ):
            assert client.post('/api/people', json={'name': 'Denied'}, headers=headers).status_code == 403
        assert client.post('/api/people', data={'name': 'Denied'}).status_code == 415

        assert client.post('/api/people', json={'name': 'Browser'},
                           headers={'Origin': ORIGIN, 'Sec-Fetch-Site': 'same-origin'}).status_code == 201
        assert client.post('/api/people', json={'name': 'CLI'}).status_code == 201
        names = {person['name'] for person in client.get('/api/snapshot').json()['people']}
        assert names == {'Browser', 'CLI'}


def test_basic_remains_required_on_direct_ip(tmp_path):
    password = tmp_path/'password'
    password.write_text('fixture-pass\n')
    config = Config(data_dir=tmp_path/'data', viewer_password_file=password)
    with TestClient(create_app(config), base_url=ORIGIN) as client:
        response = client.get('/')
        assert response.status_code == 401 and response.headers['WWW-Authenticate'].startswith('Basic ')
        assert client.get('/', auth=('monitor', 'wrong')).status_code == 401
        auth = ('monitor', 'fixture-pass')
        assert client.get('/', auth=auth).status_code == 200
        assert client.post('/api/people', auth=auth, json={'name': 'Denied'},
                           headers={'Origin': 'http://elsewhere.invalid'}).status_code == 403
        assert client.post('/api/people', auth=auth, json={'name': 'Allowed'},
                           headers={'Origin': ORIGIN}).status_code == 201


@pytest.mark.parametrize(('settings', 'connect_host', 'headers', 'status', 'challenge'), [
    ({}, '127.0.0.1', {}, 200, ''),
    ({'bind_host': '127.0.0.1'}, '127.0.0.1', {}, 200, ''),
    ({'bind_host': IP}, IP, {}, 200, ''),
    ({'bind_host': '::'}, '::1', {}, 200, ''),
    ({'bind_host': '::1'}, '::1', {}, 200, ''),
    ({'bind_host': IP, 'viewer_password_file': 'password'}, IP, {}, 401, 'Basic realm="Wattline"'),
    ({'server': {'host': TEAM_HOST}}, '127.0.0.1', {'Host': TEAM_HOST, 'X-Forwarded-Proto': 'https'}, 200, ''),
])
def test_health_probe_uses_effective_access_mode(tmp_path, monkeypatch, settings, connect_host,
                                                 headers, status, challenge):
    connection_type = Mock()
    connection = connection_type.return_value
    response = connection.getresponse.return_value
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    response.status = status
    response.getheader.return_value = challenge
    monkeypatch.setattr(http.client, 'HTTPConnection', connection_type)
    check = runpy.run_path(str(Path(__file__).resolve().parents[1]/'docker/healthcheck.py'))['check']
    check(Config(data_dir=tmp_path, port=PORT, **settings))
    connection_type.assert_called_once_with(connect_host, PORT, timeout=3)
    connection.request.assert_called_once_with('GET', '/', headers=headers)
    connection.close.assert_called_once()
    if status == 401:
        response.getheader.return_value = 'Bearer'
        with pytest.raises(SystemExit, match='Basic challenge'):
            check(Config(data_dir=tmp_path, port=PORT, **settings))

    response.status = 403
    with pytest.raises(SystemExit, match='HTTP status 403'):
        check(Config(data_dir=tmp_path, port=PORT, **settings))
