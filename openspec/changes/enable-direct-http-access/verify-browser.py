"""Verify real Chromium cookie behavior and a browser write over non-loopback TCP."""

from datetime import datetime, timezone
from http.client import HTTPConnection
import json
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from playwright.sync_api import sync_playwright

from wattline.history import History


def wait_for_http(process, address, port):
    deadline = time.monotonic() + 10
    while process.poll() is None and time.monotonic() < deadline:
        connection = HTTPConnection(address, port, timeout=1)
        try:
            connection.request('GET', '/')
            if connection.getresponse().status == 200:
                return
        except OSError:
            pass
        finally:
            connection.close()
        time.sleep(.05)
    raise RuntimeError('The synthetic server did not start')


def exercise(address, port, day):
    url = f'http://{address}:{port}'
    archive = '/api/machines/fixture/archive-analysis'
    charts = f'{archive}/series?start={day}&end={day}'

    def fetch(page, path, body=None):
        return page.evaluate("""async ([path, body]) => {
            const res = await fetch(path, body === null ? {} : {
                method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
            });
            return {status:res.status, data:await res.json()};
        }""", [path, body])

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=['--no-proxy-server'])
        first, second = browser.new_context(), browser.new_context()
        one, two = first.new_page(), second.new_page()
        try:
            for page in (one, two):
                assert page.goto(url).status == 200
                assert page.evaluate('isSecureContext') is False
            assert fetch(one, '/api/people', {'name': 'Browser fixture'})['status'] == 201
            assert [p['name'] for p in fetch(two, '/api/snapshot')['data']['people']] == ['Browser fixture']
            assert fetch(one, archive, {})['status'] == 200
            one.wait_for_function(
                """async path => (await (await fetch(path)).json()).status === 'ready'""",
                arg=archive, timeout=5000,
            )
            assert fetch(one, charts)['data']['points'][0]['values'] == [37]
            [cookie] = [c for c in first.cookies(url) if c['name'] == 'wattline-archive']
            assert cookie['httpOnly'] and not cookie['secure'] and cookie['sameSite'] == 'Strict'
            assert cookie['domain'] == address and cookie['path'] == '/'
            assert 'wattline-archive' not in one.evaluate('document.cookie')
            assert fetch(two, archive)['status'] == 404 and fetch(two, charts)['status'] == 409
            assert fetch(two, archive, {})['status'] == 200
            [other] = [c for c in second.cookies(url) if c['name'] == cookie['name']]
            assert other['value'] != cookie['value']
        finally:
            browser.close()
    print('Chromium: non-secure IP origin read/write, separate archive sessions and chart access passed')


def main():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(('192.0.2.1', 9))  # Ask the kernel for a local address without sending a packet.
        address = probe.getsockname()[0]
    assert not address.startswith('127.')
    with socket.socket() as probe:
        probe.bind((address, 0))
        port = probe.getsockname()[1]
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        config = root/'config.json'
        config.write_text(json.dumps({'data_dir': 'data', 'bind_host': address, 'port': port,
                                      'machines': [{'id': 'fixture', 'expected_host_id': 'a'*32, 'mode': 'ssh',
                                                    'ssh_alias': 'node.invalid', 'enabled': False}]}))
        now = int(time.time()*1000) - 60_000
        history = History(root/'data')
        history.prepare()
        try:
            history.append('a'*32, 'epoch', {
                'observed_at': now, 'received_at': now, 'source': 'ssh', 'boot': 'fixture',
                'status': 'normal', 'metrics': {'cpu_percent': 37},
            })
        finally:
            history.close()
        with (root/'server.log').open('w+') as log:
            server = subprocess.Popen([sys.executable, '-m', 'wattline', '--config', str(config)],
                                      stdout=log, stderr=subprocess.STDOUT)
            try:
                wait_for_http(server, address, port)
                exercise(address, port, datetime.fromtimestamp(now/1000, timezone.utc).date().isoformat())
            except Exception:
                log.seek(0)
                print(log.read(), file=sys.stderr)
                raise
            finally:
                if server.poll() is None:
                    server.terminate()
                    try:
                        server.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait()


if __name__ == '__main__':
    main()
