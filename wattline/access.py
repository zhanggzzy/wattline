"""Direct HTTP and private Tailnet request boundaries."""
from ipaddress import ip_address
import re
from secrets import token_urlsafe

from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field


class ServerAccess(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    host: str = Field(max_length=253, pattern=r'^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+ts\.net$')


ARCHIVE_COOKIE = '__Host-wattline-archive'
HTTP_ARCHIVE_COOKIE = 'wattline-archive'
TOKEN = re.compile(r'[A-Za-z0-9_-]{43}')
HTTP_AUTHORITY = re.compile(r'(\[[0-9a-f:.]+\]|[a-z0-9.]+)(?::([0-9]{1,5}))?', re.ASCII | re.IGNORECASE)


def direct_origin(authority):
    match = HTTP_AUTHORITY.fullmatch(authority)
    if not match:
        return None
    host, port = match.groups()
    if port is not None:
        port = int(port)
        if not 1 <= port <= 65535:
            return None
    host = host.lower()
    if host != 'localhost':
        bracketed = host.startswith('[')
        try:
            ip = ip_address(host[1:-1] if bracketed else host)
        except ValueError:
            return None
        if bracketed != (ip.version == 6) or ip.is_unspecified or ip.is_multicast:
            return None
        host = f'[{ip.compressed}]' if bracketed else str(ip)
    return f'http://{host}' + (f':{port}' if port not in (None, 80) else '')


def authorize_direct(request):
    hosts = request.headers.getlist('host')
    origin = direct_origin(hosts[0]) if len(hosts) == 1 else None
    if origin is None:
        return PlainTextResponse('Wattline access denied', status_code=400)
    # Headerless API clients are allowed. Write routes also require JSON.
    if request.method not in ('GET', 'HEAD', 'OPTIONS') and (
        request.headers.getlist('origin') not in ([], [origin])
        or request.headers.getlist('sec-fetch-site') not in ([], ['same-origin'])
    ):
        return PlainTextResponse('Wattline access denied', status_code=403)
    return None


def authorize_server(request, config):
    def one(name):
        values = request.headers.getlist(name)
        return values[0] if len(values) == 1 else None

    if one('host') not in (config.host, config.host + ':443'):
        return PlainTextResponse('Wattline access denied', status_code=400)
    if (not request.client or request.client.host != '127.0.0.1'
            or one('x-forwarded-proto') != 'https'
            or request.headers.getlist('tailscale-funnel-request')):
        return PlainTextResponse('Wattline access denied', status_code=403)
    if request.method not in ('GET', 'HEAD') and (
        one('origin') != 'https://' + config.host
        or request.headers.getlist('sec-fetch-site') not in ([], ['same-origin'])
    ):
        return PlainTextResponse('Wattline access denied', status_code=403)
    return None


def trusted_ssh_management(request, config):
    # Access middleware has already enforced Basic or private Serve.
    if config.server is not None or config.viewer_password_file is not None:
        return True
    if not request.client:
        return False
    authority = HTTP_AUTHORITY.fullmatch(request.headers.get('host', ''))
    if not authority:
        return False
    host = authority[1].lower()
    try:
        return ip_address(request.client.host).is_loopback and (
            host == 'localhost' or ip_address(host.strip('[]')).is_loopback
        )
    except ValueError:
        return False


def archive_client(request, response, *, private_https):
    cookie = ARCHIVE_COOKIE if private_https else HTTP_ARCHIVE_COOKIE
    token = request.cookies.get(cookie, '')
    if not TOKEN.fullmatch(token):
        token = token_urlsafe(32)
        response.set_cookie(cookie, token, secure=private_https, httponly=True, samesite='strict')
    return token
