import asyncio
import copy
import io
import json
from types import SimpleNamespace

from pydantic import ValidationError
import pytest

from wattline.config import Config, Machine
from wattline.feishu import AlertNotifier, GroupBot, Webhook, UNKNOWN_LABEL, event_query, reply_summary
from wattline.feishu_config import BotSettings, WebhookSettings
from wattline.feishu_worker import reply_request
from wattline.resources import close_alerts, update_alerts
from wattline.service import Monitor


NOW = 1_790_000_000_000


class FakeTransport:
    url = 'synthetic-destination'

    def __init__(self, *outcomes):
        self.outcomes = iter(outcomes)
        self.messages = []

    def send(self, text, _now):
        self.messages.append(text)
        outcome = next(self.outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def test_default_channels_off_and_invalid_secrets_are_not_echoed(tmp_path):
    no_config = Config(data_dir=tmp_path).feishu
    assert no_config.webhook is None and no_config.bot is None
    with pytest.raises(ValidationError) as error:
        Config(data_dir=tmp_path, feishu={'bot':{'app_secret':'synthetic-input-do-not-echo'}})
    assert 'synthetic-input-do-not-echo' not in str(error.value)


def watch_config(tmp_path):
    node = Machine(id='machine-private', name='PRIVATE-name', expected_host_id='a'*32,
                   mode='ssh', ssh_alias='private.example.test')
    return Config(machines=(node,), data_dir=tmp_path)


async def start_monitor(config, clock):
    monitor = Monitor(config, clock=clock)
    monitor.start_sampler = lambda _node: None
    await monitor.load_registry()
    return monitor


def observe(monitor, at, abnormal=True, *, closed=False):
    with monitor.history.connect() as db:
        if closed:
            close_alerts(db, 'machine-private', at, 'disabled')
        elif abnormal:
            update_alerts(db, 'machine-private', 'gpu', 'Private runtime name', at,
                          {'collection':('critical','PRIVATE 192.0.2.23 root@host token')}, {}, None)
        else:
            update_alerts(db, 'machine-private', 'gpu', 'Private runtime name', at,
                          {}, {'collection':'private recovery details'}, at)


async def test_outbox_repeated_faults_retry_across_restart_and_recovery(tmp_path, caplog):
    now = NOW
    config = watch_config(tmp_path)
    settings = WebhookSettings(url_file=tmp_path/'unused', sustained_seconds=10, max_attempts=3,
                               published={'machine-private':'Compute 01'})
    transport = FakeTransport(OSError('PRIVATE network token'), True, True)
    monitor = await start_monitor(config, lambda: now)
    try:
        observe(monitor, now-60000)
        observe(monitor, now-10000)
        notifier = AlertNotifier(monitor, settings, transport)
        assert not await notifier.tick()  # first enable does not backfill
        observe(monitor, now, abnormal=False)

        now += 1000
        observe(monitor, now)
        observe(monitor, now, abnormal=False)
        assert not await notifier.tick()  # brief fault

        now += 1000
        observe(monitor, now)
        now += 15000
        observe(monitor, now-15000)  # duplicate observation does not establish duration
        assert not await notifier.tick()
        observe(monitor, now)
        assert await notifier.tick() and len(transport.messages) == 1
        assert not await notifier.tick()
    finally:
        await monitor.close()

    monitor = await start_monitor(config, lambda: now)
    try:
        notifier = AlertNotifier(monitor, settings, transport)
        now += 14999
        assert not await notifier.tick()
        now += 1
        assert await notifier.tick()
        now += 500
        observe(monitor, now, abnormal=False)
        assert await notifier.tick() and not await notifier.tick()
        sent = transport.messages
        assert len(sent) == 3 and sent[0] == sent[1]
        assert '持续异常' in sent[0] and '已确认恢复' in sent[2]
        assert all('Compute 01' in msg and 'PRIVATE' not in msg and '192.0.2.23' not in msg for msg in sent)
        assert 'PRIVATE' not in caplog.text
        with monitor.history.connect(read=True) as db:
            assert db.execute('SELECT phase,attempts FROM feishu_delivery ORDER BY phase').fetchall() == [
                ('onset',2),('recovery',1),
            ]
    finally:
        await monitor.close()


async def test_outbox_exhaustion_and_administrative_closure_do_not_recover(tmp_path):
    now = NOW
    config = watch_config(tmp_path)
    settings = WebhookSettings(url_file=tmp_path/'unused', sustained_seconds=10, max_attempts=2,
                               published={'machine-private':'Published'})
    transport = FakeTransport(False, False, True)
    monitor = await start_monitor(config, lambda: now)
    try:
        notifier = AlertNotifier(monitor, settings, transport)
        assert not await notifier.tick()
        observe(monitor, now)
        now += 10000
        observe(monitor, now)
        assert await notifier.tick()
        now += 15000
        assert await notifier.tick()
        now += 120000
        assert not await notifier.tick()  # exhausted
        observe(monitor, now, abnormal=False)
        assert not await notifier.tick()  # no successful alert to recover
        now += 1
        observe(monitor, now)
        now += 10000
        observe(monitor, now)
        assert await notifier.tick()
        observe(monitor, now+1, closed=True)
        now += 2
        assert not await notifier.tick()
        assert len(transport.messages) == 3 and all('持续异常' in text for text in transport.messages)
    finally:
        await monitor.close()


def signed_webhook_request(tmp_path):
    url, key = tmp_path/'hook', tmp_path/'key'
    url.write_text('https://open.feishu.cn/open-apis/bot/v2/hook/fixture-not-a-real-hook')
    key.write_text('test-signing-secret')
    for path in (url,key):
        path.chmod(0o600)
    return Webhook(WebhookSettings(url_file=url, signing_secret_file=key, published={'private':'Public'}))


def test_signed_webhook_only_accepts_successful_application_result(tmp_path):
    webhook = signed_webhook_request(tmp_path)
    replies = iter([b'{"code":0}', b'{"code":19021}', b'{}', b'{"code":false}'])
    requests = []

    def fake_open(request, timeout):
        assert timeout == 5
        requests.append(json.loads(request.data))
        return io.BytesIO(next(replies))

    webhook.opener.open = fake_open
    assert webhook.send('safe text', NOW)
    assert not any(webhook.send('safe text', NOW) for _ in range(3))
    assert set(requests[0]) == {'timestamp','sign','msg_type','content'}
    assert requests[0]['timestamp'] == str(NOW//1000)
    assert requests[0]['content'] == {'text':'safe text'}
    assert requests[0]['sign'] == 'jIsP04i68EqFkEp6FqpcNK1+BSjPP9mLzthoJh9bncM='
    assert 'secret' not in str(requests[0])


def bot_settings(path):
    return BotSettings(app_id='cli_example', app_secret_file=path/'unused', tenant_key='tenant1',
                       bot_open_id='ou_self', groups={'oc_allowed':{'machine-private':'Compute A'},
                                                    'oc_second':{'nonexistent':'Compute B'}})


def sample_event():
    return {
        'schema':'2.0',
        'header':{'event_type':'im.message.receive_v1', 'app_id':'cli_example','tenant_key':'tenant1',
                  'create_time':str(NOW), 'event_id':'fixture'},
        'event':{'sender':{'sender_type':'user','tenant_key':'tenant1'}, 'message':{
            'create_time':str(NOW), 'message_id':'om_query123', 'chat_id':'oc_allowed',
            'chat_type':'group', 'message_type':'text', 'content':json.dumps({'text':'@_user_1 状态'}),
            'mentions':[{'id':{'open_id':'ou_self'},'key':'@_user_1'}],
        }},
    }


def namespace(item):
    if isinstance(item, dict):
        return SimpleNamespace(**{key:namespace(val) for key,val in item.items()})
    if isinstance(item, list):
        return [namespace(val) for val in item]
    return item


async def test_group_query_is_scoped_and_deduplication_survives_restart(tmp_path):
    settings = bot_settings(tmp_path)
    event = sample_event()
    query = event_query(namespace(event), settings, NOW)
    assert query == {'chat':'oc_allowed','message':'om_query123','label':None,'at':str(NOW)}
    event['event']['message']['content'] = json.dumps({'text':'@_user_1 status Compute A'})
    assert event_query(namespace(event), settings, NOW)['label'] == 'Compute A'
    config = watch_config(tmp_path)
    monitor = await start_monitor(config, lambda: NOW)
    try:
        answers = [await reply_summary(monitor, settings, query) for _ in range(2)]
        assert answers == ['Wattline · 机器登记状态\nCompute A · 未登记 · 2026-09-21 14:13:20Z', None]
        wrong_group = dict(query, chat='oc_second', label='Compute A', message='om_different')
        assert await reply_summary(monitor, settings, wrong_group) == UNKNOWN_LABEL
        assert await reply_summary(monitor, settings, dict(wrong_group, label="Compute B", message="om_missing")) == UNKNOWN_LABEL
        with monitor.history.connect(read=True) as db:
            digest, expiry = db.execute('SELECT * FROM feishu_seen LIMIT 1').fetchone()
            assert len(digest) == 64 and 'query123' not in digest and expiry > NOW
    finally:
        await monitor.close()
    monitor = await start_monitor(config, lambda: NOW)
    try:
        assert await reply_summary(monitor, settings, query) is None
    finally:
        await monitor.close()


@pytest.mark.parametrize('section,key,value', [
    ('header','app_id','cli_other'), ('header','tenant_key','tenant2'),
    ('header','create_time',str(NOW-400000)), ('sender','sender_type','app'), ('sender','tenant_key','tenant2'),
    ('message','chat_type','p2p'), ('message','chat_id','oc_denied'), ('message','message_type','image'),
    ('message','mentions',[]), ('message','mentions',[{'id':{'open_id':'ou_other'},'key':'@_user_1'}]),
    ('message','content','{"text":"@different status"}'),
    ('message','content','{"text":"@_user_1"}'), ('message','create_time',str(NOW-300001)),
])
def test_rejects_events_without_exact_query_and_origin(tmp_path, section, key, value):
    event = copy.deepcopy(sample_event())
    dest = event['header'] if section == 'header' else event['event'][section]
    dest[key] = value
    assert event_query(namespace(event), bot_settings(tmp_path), NOW) is None


def test_sdk_model_and_reply_format_entirely_offline(tmp_path):
    lark = pytest.importorskip('lark_oapi')
    received = []
    dispatcher = (lark.EventDispatcherHandler.builder('', '')
                  .register_p2_im_message_receive_v1(received.append).build())
    dispatcher._do_without_validation(json.dumps(sample_event()).encode())
    request = event_query(received[0], bot_settings(tmp_path), NOW)
    built = reply_request(lark, request['message'], 'Only safe summary')
    assert built.paths['message_id'] == 'om_query123'
    assert built.body.msg_type == 'text' and json.loads(built.body.content) == {'text':'Only safe summary'}
    assert built.body.uuid == reply_request(lark, request['message'], 'Only safe summary').body.uuid


async def test_private_worker_exchange_and_shutdown(tmp_path, monkeypatch):
    pytest.importorskip('lark_oapi')
    settings = bot_settings(tmp_path)
    settings.app_secret_file.write_text('synthetic-app-secret')
    settings.app_secret_file.chmod(0o600)
    receipt = tmp_path/'fake-child-reply.json'
    start = asyncio.create_subprocess_exec
    children = []
    query = event_query(namespace(sample_event()), settings, NOW)
    code = """import json, pathlib, sys, time
settings = json.loads(sys.stdin.readline())
assert settings['app_id'] == 'cli_example'
print(sys.argv[2], flush=True)
pathlib.Path(sys.argv[1]).write_text(sys.stdin.readline())
time.sleep(5)
"""

    async def spawn(executable, *args, **kwargs):
        assert args == ('-m','wattline.feishu_worker')
        child = await start(executable, '-c', code, str(receipt), json.dumps(query), **kwargs)
        children.append(child)
        return child

    monkeypatch.setattr(asyncio,'create_subprocess_exec',spawn)
    monitor = await start_monitor(watch_config(tmp_path), lambda: NOW)
    task = asyncio.create_task(GroupBot(monitor, settings).process())
    try:
        for _ in range(200):
            if receipt.exists() and receipt.stat().st_size or task.done():
                break
            await asyncio.sleep(.01)
        assert json.loads(receipt.read_text()) == 'Wattline · 机器登记状态\nCompute A · 未登记 · 2026-09-21 14:13:20Z'
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await monitor.close()
    assert len(children) == 1 and children[0].returncode is not None
