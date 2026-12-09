"""Exercise the real Compose image on a local Linux Docker Engine, without node fixtures."""

import argparse
from pathlib import Path
import subprocess
import tempfile
from uuid import uuid4


SEED = r"""
from pathlib import Path
import json
import os
import socket
import sys

mode, port = sys.argv[1:]
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
    s.connect(('192.0.2.1', 9))  # Select a local address, without sending a packet.
    address = s.getsockname()[0]
assert not address.startswith('127.')
if not port:
    with socket.socket() as s:
        s.bind(('0.0.0.0', 0))
        port = str(s.getsockname()[1])
config = {'data_dir': '/var/lib/wattline/data', 'port': int(port), 'machines': []}
if mode == 'explicit':
    config.update(bind_host=address, viewer_password_file='fixture-password')
elif mode == 'loopback':
    config.update(bind_host='127.0.0.1')
elif mode == 'private':
    config.update(server={'host': 'wattline.fixture.ts.net'})
for folder in (Path('/config'), Path('/data')):
    os.chown(folder, 10001, 10001)
    folder.chmod(0o700)
for filename, contents in (('config.json', json.dumps(config)), ('fixture-password', 'synthetic')):
    path = Path('/config') / filename
    path.write_text(contents)
    os.chown(path, 10001, 10001)
    path.chmod(0o600)
print(address, port)
"""

PROBE = r"""
import base64
import http.client
import json
import sys

mode, address, port = sys.argv[1:]
port = int(port)

def request(host, path='/', headers=None, *, name=None):
    connection = http.client.HTTPConnection(host, port, timeout=4)
    request_headers = dict(headers or {})
    if name is not None:
        request_headers['Content-Type'] = 'application/json'
    try:
        connection.request('GET' if name is None else 'POST', path,
                           None if name is None else json.dumps({'name': name}), request_headers)
        response = connection.getresponse()
        return response.status, response.read(), response.getheader('WWW-Authenticate', '')
    finally:
        connection.close()

def unreachable(host):
    try:
        request(host)
    except ConnectionRefusedError:
        return
    raise AssertionError('Unexpected listener')

def names(host, headers=None):
    status, data, _ = request(host, '/api/snapshot', headers)
    assert status == 200
    snapshot = json.loads(data)
    assert snapshot['machines'] == []
    return {person['name'] for person in snapshot['people']}

loopback = '127.0.0.1'
origin = f'http://{address}:{port}'
if mode == 'default':
    status, body, _ = request(address)
    assert status == request(loopback)[0] == 200 and b'<!DOCTYPE html>'.lower() in body.lower()
    assert request(address, '/static/monitor.js')[0] == 200
    assert request(address, headers={'Host': 'wrong.invalid', 'X-Forwarded-Host': address})[0] == 400
    assert request(address, '/api/people', {'Origin': 'http://other.invalid',
                                           'X-Forwarded-Host': 'other.invalid'}, name='Denied')[0] == 403
    assert request(address, '/api/people', {'Origin': origin, 'Sec-Fetch-Site': 'same-origin'},
                   name='Synthetic')[0] == 201
    assert names(address) == {'Synthetic'}
elif mode == 'explicit':
    unreachable(loopback)
    status, _, challenge = request(address)
    assert status == 401 and challenge.startswith('Basic ')
    assert request(address, headers={'Authorization': 'Basic bad'})[0] == 401
    auth = {'Authorization': 'Basic ' + base64.b64encode(b'monitor:synthetic').decode()}
    assert request(address, headers=auth)[0] == 200 and names(address, auth) == {'Synthetic'}
elif mode == 'loopback':
    unreachable(address)
    assert request(loopback)[0] == 200 and names(loopback) == {'Synthetic'}
elif mode == 'private':
    unreachable(address)
    domain = 'wattline.fixture.ts.net'
    proxy = {'Host': domain, 'X-Forwarded-Proto': 'https'}
    assert request(loopback)[0] == 400
    assert request(loopback, headers={'Host': domain})[0] == 403
    assert request(loopback, headers={**proxy, 'Tailscale-Funnel-Request': '?1'})[0] == 403
    assert request(loopback, headers=proxy)[0] == 200
    assert request(loopback, '/api/people', proxy, name='Denied')[0] == 403
    assert request(loopback, '/api/people', {**proxy, 'Origin': 'https://' + domain}, name='Private')[0] == 201
    assert names(loopback, proxy) == {'Synthetic', 'Private'}
else:
    raise AssertionError('Unknown mode')
print(f'{mode}: HTTP reachability and access policy passed')
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--context', required=True, help='Docker context for a local Unix socket')
    args = parser.parse_args()
    docker = ['docker', '--context', args.context]
    endpoint = subprocess.check_output([*docker, 'context', 'inspect', args.context,
                                        '--format', '{{.Endpoints.docker.Host}}'], text=True).strip()
    if not endpoint.startswith('unix:///'):
        parser.error('Use a local Unix-socket Docker context')
    if subprocess.check_output([*docker, 'info', '--format', '{{.OSType}}'], text=True).strip() != 'linux':
        parser.error('Use a local Linux Docker Engine')

    repo = Path(__file__).resolve().parents[3]
    project = 'wattline-http-fixture-' + uuid4().hex[:10]
    with tempfile.TemporaryDirectory() as directory:
        override = Path(directory)/'compose.fixture.yaml'
        override.write_text(f"""services:
  wattline:
    image: {project}:test
    volumes:
      - fixture-config:/etc/wattline:ro
      - fixture-data:/var/lib/wattline/data
  seed:
    image: {project}:test
    user: "0:0"
    network_mode: host
    volumes:
      - fixture-config:/config
      - fixture-data:/data
volumes:
  fixture-config: {{}}
  fixture-data: {{}}
""")
        compose = [*docker, 'compose', '--env-file', '/dev/null', '-p', project,
                   '-f', str(repo/'compose.yaml'), '-f', str(override)]

        def run(*command, script=None, capture=False):
            return subprocess.run([*compose, *command], input=script, text=True, check=True,
                                  stdout=subprocess.PIPE if capture else None).stdout

        try:
            run('config', '-q')
            run('build', 'wattline')
            port = ''
            for mode in ('default', 'explicit', 'loopback', 'private'):
                if port:
                    run('stop', 'wattline')
                address, port = run('run', '--rm', '--no-deps', '-T', 'seed', 'python', '-', mode, port,
                                    script=SEED, capture=True).split()
                run('up', '--no-build', '--no-deps', '--wait', '--wait-timeout', '45', 'wattline')
                container = run('ps', '-q', 'wattline', capture=True).strip()
                info = subprocess.check_output([*docker, 'inspect', '--format',
                                                '{{.HostConfig.NetworkMode}} {{len .HostConfig.PortBindings}} '
                                                '{{.Config.User}} {{.State.Health.Status}}', container], text=True)
                assert info.strip() == 'host 0 10001:10001 healthy', info
                run('exec', '-T', 'wattline', 'python', '/usr/local/lib/wattline-healthcheck.py')
                run('exec', '-T', 'wattline', 'python', '-', mode, address, port, script=PROBE)
                print(f'{mode}: packaged health probe passed', flush=True)
        finally:
            run('down', '--volumes', '--rmi', 'all', '--remove-orphans')


if __name__ == '__main__':
    main()
