"""Check the existing local UI route without opening a separate health endpoint."""

from contextlib import closing
from http.client import HTTPConnection

from wattline.config import Config


def check(config):
    host = {'0.0.0.0': '127.0.0.1', '::': '::1'}.get(config.listen_host, config.listen_host)
    headers = {}
    if config.server:
        # The auth middleware trusts processes on the Docker host's loopback.
        headers = {'Host': config.server.host, 'X-Forwarded-Proto': 'https'}
    expected = 401 if config.viewer_password_file else 200
    with closing(HTTPConnection(host, config.port, timeout=3)) as connection:
        connection.request('GET', '/', headers=headers)
        with connection.getresponse() as response:
            if response.status != expected:
                raise SystemExit(f'Wattline HTTP status {response.status}, expected {expected}')
            if expected == 401 and not response.getheader('WWW-Authenticate', '').startswith('Basic '):
                raise SystemExit('Wattline did not return the expected Basic challenge')


def main():
    check(Config.read('/etc/wattline/config.json'))


if __name__ == '__main__':
    main()
