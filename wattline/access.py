"""Private Tailnet ingress. Processes on the backend host are trusted."""
import re
from secrets import token_urlsafe

from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field


class ServerAccess(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    host: str = Field(max_length=253, pattern=r'^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+ts\.net$')


ARCHIVE_COOKIE = '__Host-wattline-archive'
TOKEN = re.compile(r'[A-Za-z0-9_-]{43}')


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


def archive_client(request, response):
    token = request.cookies.get(ARCHIVE_COOKIE, '')
    if not TOKEN.fullmatch(token):
        token = token_urlsafe(32)
        response.set_cookie(ARCHIVE_COOKIE, token, secure=True, httponly=True, samesite='strict')
    return token
