"""Feishu outbound channels. No event webhook is exposed by the web app."""
import asyncio
import base64
from datetime import UTC, datetime
import hashlib
import hmac
from importlib.util import find_spec
import json
import logging
import re
import sqlite3
import sys
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .feishu_config import secret
from .feishu_store import activate_webhook, first_message, reserve_delivery, sent_delivery


log = logging.getLogger(__name__)
_WEBHOOK = re.compile(r'https://open\.feishu\.cn/open-apis/bot/v2/hook/[a-zA-Z0-9_-]{12,128}')
_MESSAGE = re.compile(r'om_[a-zA-Z0-9]{1,100}')
_MENTION = re.compile(r'@_user_[1-9][0-9]{0,2}')
UNKNOWN_LABEL = '未找到该发布标签。请 @ Wattline 发送「状态」查看本群发布列表。'


def utc(at):
    return datetime.fromtimestamp(at / 1000, UTC).strftime('%Y-%m-%d %H:%M:%SZ')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Webhook:
    def __init__(self, settings):
        self.url = secret(settings.url_file)
        if not _WEBHOOK.fullmatch(self.url):
            raise ValueError('Feishu webhook requires the official HTTPS v2 hook URL')
        self.signing_secret = secret(settings.signing_secret_file) if settings.signing_secret_file else None
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def send(self, text, now):
        body = {'msg_type':'text', 'content':{'text':text}}
        if self.signing_secret:
            stamp = str(now // 1000)
            key = (stamp+'\n'+self.signing_secret).encode()
            body.update(timestamp=stamp, sign=base64.b64encode(hmac.digest(key, b'', 'sha256')).decode())
        request = Request(self.url, json.dumps(body).encode(), {'Content-Type':'application/json'})
        with self.opener.open(request, timeout=5) as response:
            result = json.loads(response.read(4096))
        code = result.get('code', result.get('StatusCode')) if isinstance(result, dict) else None
        return type(code) is int and code == 0


class AlertNotifier:
    def __init__(self, service, settings, transport=None):
        self.service = service
        self.settings = settings
        self.transport = transport or Webhook(settings)
        self.channel = hashlib.sha256(self.transport.url.encode()).hexdigest()
        self.activated = False

    async def tick(self):
        if not self.service.registry_loaded:
            return False
        history = self.service.history
        now = self.service.clock()
        if not self.activated:
            await self.service.write(activate_webhook, history, self.channel, now)
            self.activated = True
        item = await self.service.write(reserve_delivery, history, self.settings, now)
        if item is None:
            return False
        phase = item['phase']
        title = '持续异常' if phase == 'onset' else '已确认恢复'
        message = f"Wattline · {title}\n{item['label']} · {utc(item['observed_at'])}\n#{item['alert']}/{phase}"
        try:
            ok = await asyncio.to_thread(self.transport.send, message, now)
        except Exception:
            ok = False
        if ok:
            await self.service.write(sent_delivery, history, item['alert'], phase, self.service.clock())
        else:
            log.warning('Feishu alert not delivered (attempt %d/%d)', item['attempts']+1, self.settings.max_attempts)
        return True

    async def run(self):
        while True:
            try:
                await self.tick()
            except (OSError, sqlite3.Error):
                log.warning('Feishu alert state temporarily unavailable')
            await asyncio.sleep(2)


def fresh_event(at, now):
    return type(at) is str and len(at) == 13 and at.isascii() and at.isdigit() and -15000 <= now-int(at) <= 300000


def event_query(data, config, now):
    """Only called by the SDK's authenticated websocket handler."""
    try:
        header, event = data.header, data.event
        msg, sender = event.message, event.sender
        if (header.app_id != config.app_id or header.tenant_key != config.tenant_key
                or header.event_type != 'im.message.receive_v1' or not fresh_event(header.create_time, now)
                or sender.sender_type != 'user' or sender.tenant_key != config.tenant_key
                or msg.chat_type != 'group' or msg.chat_id not in config.groups or msg.message_type != 'text'
                or not _MESSAGE.fullmatch(msg.message_id) or not fresh_event(msg.create_time, now)
                or not isinstance(msg.content, str) or len(msg.content) > 512 or len(msg.mentions or ()) != 1):
            return None
        mention = msg.mentions[0]
        if mention.id.open_id != config.bot_open_id or not _MENTION.fullmatch(mention.key):
            return None
        text = json.loads(msg.content)['text']
        if not isinstance(text, str):
            return None
        tokens = text.strip().split(maxsplit=2)
        if len(tokens) < 2 or tokens[0] != mention.key or tokens[1].lower() not in ('状态', 'status'):
            return None
        query = tokens[2] if len(tokens) == 3 else None
        if query is not None and query not in config.groups[msg.chat_id].values():
            query = ''  # Do not send arbitrary chat content to the main process.
        return {'chat':msg.chat_id,'message':msg.message_id,'label':query,'at':msg.create_time}
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


async def reply_summary(service, config, payload):
    """Receives only minimized queries over the private worker pipe."""
    if not service.registry_loaded or not isinstance(payload, dict):
        return None
    chat, message, label = (payload.get(key) for key in ('chat','message','label'))
    now = service.clock()
    if (not isinstance(chat, str) or chat not in config.groups or not isinstance(message, str)
            or not _MESSAGE.fullmatch(message) or not fresh_event(payload.get('at'), now)):
        return None
    digest = hashlib.sha256(f'{config.app_id}\0{message}'.encode()).hexdigest()
    if not await service.write(first_message, service.history, digest, now):
        return None
    sources = {node.id: nodes[0] for nodes in service.machine_roster().values() for node in nodes}
    lines = ['Wattline · 机器登记状态']
    # A published source of a verified merged machine projects canonical assignees.
    for id, name in config.groups[chat].items():
        if id not in sources or label is not None and label != name:
            continue
        record = service.user_view(sources[id].history_key)
        status = ('共享' if record['assignment_mode'] == 'shared'
                  else '已登记' if record['assigned_users'] else '未登记')
        lines.append(f'{name} · {status} · {utc(now)}')
    return '\n'.join(lines) if len(lines) > 1 else UNKNOWN_LABEL


class GroupBot:
    def __init__(self, service, settings):
        if find_spec('lark_oapi') is None:
            raise ValueError('Install wattline[feishu] for the Feishu application bot')
        secret(settings.app_secret_file)  # fail early, without starting any connections
        self.service = service
        self.settings = settings

    async def process(self):
        process = await asyncio.create_subprocess_exec(
            sys.executable, '-m', 'wattline.feishu_worker', stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=8192,
        )
        try:
            process.stdin.write(self.settings.model_dump_json().encode()+b'\n')
            await process.stdin.drain()
            while row := await process.stdout.readline():
                try:
                    text = await asyncio.wait_for(reply_summary(self.service, self.settings, json.loads(row)), 8)
                except (OSError, ValueError, TimeoutError, sqlite3.Error):
                    text = None
                process.stdin.write(json.dumps(text, ensure_ascii=False).encode()+b'\n')
                await process.stdin.drain()
        finally:
            process.stdin.close()
            if process.returncode is None:
                try:
                    process.terminate()
                except ProcessLookupError:
                    pass
                try:
                    await asyncio.wait_for(process.wait(), 3)
                except TimeoutError:
                    try:
                        process.kill()
                    except ProcessLookupError:
                        pass
                    await process.wait()

    async def run(self):
        while True:
            try:
                await self.process()
            except (OSError, ValueError):
                pass
            log.warning('Feishu bot worker stopped; reconnecting in 30 seconds')
            await asyncio.sleep(30)
