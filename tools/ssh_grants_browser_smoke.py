"""Exercise the SSH grant UI against synthetic HTTP and SQLite."""
import argparse
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
from ipaddress import IPv4Address
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import time
from urllib.parse import parse_qs, urlsplit

import httpx
from fastapi.testclient import TestClient
from starlette.responses import PlainTextResponse
import uvicorn
from playwright.sync_api import expect, sync_playwright

from resource_browser_smoke import open_api_page, ORIGIN
from wattline.app import create_app
from wattline.config import Config, Machine
from wattline.managed_ssh import HostKey
from wattline.service import Monitor
from wattline.ssh_grants import KEY_PREFIX


def key(n):
    return 'ssh-ed25519 '+base64.b64encode(KEY_PREFIX+bytes([n])*32).decode()


@contextmanager
def grant_api(app, address):
    if not address:
        with TestClient(app,base_url=ORIGIN,client=('192.0.2.8',50000)) as api:
            yield api
        return

    # Only the machine running this synthetic smoke can use the ephemeral listener.
    async def local_peer(scope, receive, send):
        if scope['type'] == 'http' and scope['client'][0] != address:
            await PlainTextResponse('Synthetic fixture',status_code=403)(scope,receive,send)
            return
        await app(scope,receive,send)

    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
        listener.bind((address,0))
        origin = f'http://{address}:{listener.getsockname()[1]}'
        server = uvicorn.Server(uvicorn.Config(local_peer,proxy_headers=False,log_level='warning'))
        thread = Thread(target=server.run,kwargs={'sockets':[listener]})
        thread.start()
        try:
            with httpx.Client(base_url=origin,headers={'origin':origin},trust_env=False) as api:
                deadline = time.monotonic()+10
                while not server.started:
                    if not thread.is_alive() or time.monotonic() >= deadline:
                        raise RuntimeError('Synthetic HTTP server failed to start')
                    time.sleep(.02)
                yield api
        finally:
            server.should_exit = True
            thread.join()


def grant_page(browser,api,address):
    if not address:
        return open_api_page(browser,api,has_touch=True)
    page = browser.new_page(viewport={'width':1440,'height':1000},has_touch=True)
    errors = []
    page.on('pageerror',lambda error: errors.append(str(error)))
    response = page.goto(str(api.base_url))
    assert response.ok and response.server_addr()['ipAddress'] == address
    assert page.evaluate("location.protocol === 'http:'")
    return page, errors


def browser_save(page, path, button, status, address):
    with page.expect_response(lambda response: urlsplit(response.url).path == path
                              and response.request.method in ('POST','PUT')) as saved:
        button.click()
    response = saved.value
    assert response.status == status
    if address:
        headers = response.request.all_headers()
        url = urlsplit(response.url)
        assert response.server_addr()['ipAddress'] == address
        assert headers['origin'] == f'{url.scheme}://{url.netloc}'
        # Chromium may omit Fetch Metadata on an insecure HTTP origin.
        assert headers.get('sec-fetch-site') in (None,'same-origin')
        assert headers['content-type'] == 'application/json'
        assert 'authorization' not in headers


def exercise(browser, screenshots=None, address=None):
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        rsa = root/'browser-rsa'
        subprocess.run(['/usr/bin/ssh-keygen','-q','-t','rsa','-b','2048','-N','','-f',str(rsa)],
                       check=True, timeout=10)
        rsa_public = rsa.with_suffix('.pub').read_text().rstrip('\n')
        node = Machine(id='fixture',name='Synthetic Linux',mode='ssh',ssh_alias='fixture.invalid',
                       expected_host_id='a'*32)
        config = Config(data_dir=root,machines=(node,))
        monitor = Monitor(config)
        monitor.start_sampler = lambda _node: None
        monitor.history.prepare()
        with monitor.history.connect() as db:
            db.execute('INSERT INTO machine_observations VALUES (?,?,?,?,?)',
                       (node.history_key,'aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa','host',None,monitor.clock()))
        monitor.history.close()

        async def mock_ssh(_monitor, _target, *, key=None, verify_endpoint=False, **_kwargs):
            if verify_endpoint:
                return {'state':'observed','platform':False,'external':True}
            return {'state':'written','platform':True,'external':False} if key else {
                'state':'observed','platform':False,'external':False}

        monitor.ssh_grants.ssh = mock_ssh
        with grant_api(create_app(config,monitor=monitor),address) as api:
            alice,bob,carol = [api.post('/api/people',json={'name':name}).json()['id']
                               for name in ('Alice','Bob','Carol')]
            api.post('/api/ssh-grants/keys/'+str(carol),json={'public_key':key(7)}).raise_for_status()
            api.post('/api/ssh-grants/keys/'+str(alice),json={'public_key':key(1)}).raise_for_status()
            api.put('/api/machines/fixture/assignees',json={'person_ids':[alice]}).raise_for_status()
            page, errors = grant_page(browser,api,address)
            try:
                page.set_default_timeout(7000)
                expect(page.locator('[data-grant-history]')).to_be_visible(timeout=7000)
                page.locator('#rail-links [data-workspace-people]').click()
                people_page = page.locator('#people-page')
                dialog = page.locator('#grant-dialog')
                person_action = people_page.locator(f'[data-grant-person="{bob}"]').first
                people_page.locator(f'[data-grant-keys="{bob}"]').click()
                expect(dialog).to_contain_text('编辑 SSH 公钥')
                text = dialog.get_by_label('粘贴单行 SSH 公钥（.pub）')
                text.fill(key(5))
                browser_save(page,f'/api/ssh-grants/keys/{bob}',dialog.locator('#grant-key-form button'),201,address)
                expect(dialog.locator('[data-grant-switch]')).to_have_count(1)
                if screenshots:
                    page.screenshot(path=screenshots/'people-key-editor.png', animations='disabled')
                page.locator('#grant-close').click()
                person_action.click()
                expect(dialog).to_contain_text('Bob')
                expect(dialog.locator('#grant-used-section')).to_contain_text('用过的机器')
                text.fill(key(6))
                dialog.locator('#grant-key-form button').click()
                expect(dialog.locator('[data-grant-switch]')).to_have_count(2)
                page.locator('#grant-close').click()
                expect(dialog).not_to_be_visible()
                page.locator('#rail-links [data-overview]').click()
                page.locator('#overview-tab-machine').click()
                page.locator('[data-people-directory]').click()
                page.locator(f'[data-grant-keys="{bob}"]').click()
                dialog = page.locator('#grant-dialog')
                expect(dialog).to_be_visible()
                assert dialog.locator('input[type=file]').count() == 0
                text = dialog.get_by_label('粘贴单行 SSH 公钥（.pub）')
                text.fill('restrict '+rsa_public)
                dialog.locator('#grant-key-form button').click()
                expect(dialog.locator('#grant-error')).to_contain_text('单行公钥')
                text.fill(rsa_public)
                dialog.locator('[name=note]').fill('Synthetic laptop')
                dialog.locator('#grant-key-form button').click()
                expect(dialog.locator('[data-grant-switch]')).to_have_count(3)
                page.set_viewport_size({'width':320,'height':850})
                page.emulate_media(forced_colors='active',contrast='more',reduced_motion='reduce')
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert dialog.evaluate('el => el.scrollWidth <= el.clientWidth')
                assert dialog.locator('#grant-key-form button').bounding_box()['height'] >= 44
                page.evaluate("document.documentElement.style.fontSize = '200%'")
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert dialog.evaluate('el => el.scrollWidth <= el.clientWidth')
                expect(dialog.locator('#grant-key-form button')).to_be_enabled()
                page.evaluate("document.documentElement.style.fontSize = ''")
                page.keyboard.press('Escape')
                expect(page.locator(f'[data-grant-keys="{bob}"]')).to_be_focused()
                page.locator('#people-close').click()
                page.emulate_media(forced_colors='none',contrast='no-preference',reduced_motion='no-preference')
                page.set_viewport_size({'width':1440,'height':900})
                page.locator('#host-rows [data-host="fixture"]').first.click()
                page.locator('.title-actions [data-configure-machine]').click()
                page.locator('#machine-dialog [data-edit-assignees]').click()
                page.locator('#assignee-options input[aria-label=Bob]').check()
                # Unbound target does not prevent the real ordinary assignment save.
                page.locator('#assignee-save').click()
                expect(page.locator('#assignee-dialog')).to_be_hidden()
                expect(page.locator('#machine-dialog [data-grant-save-status]')).to_contain_text('保存目标信息')
                assert api.get('/api/ssh-grants/history').json()['slots'] == []
                page.locator('#machine-dialog [data-edit-assignees]').click()
                page.locator('#assignee-options input[aria-label=Bob]').uncheck()
                page.locator('#assignee-save').click()
                expect(page.locator('#assignee-dialog')).to_be_hidden()
                page.locator('#machine-cancel').click()
                page.locator('[data-grant-machine="fixture"]').click()
                field = dialog.locator('#grant-target-form')
                expect(field).to_be_visible()
                assert field.locator('input[type=checkbox], [role=switch], [aria-pressed]').count() == 0
                assert field.locator('[name=enabled], [name=verified]').count() == 0
                field.locator('[name=host]').fill('2001:db8::7')
                field.locator('[name=port]').fill('2222')
                field.locator('[name=account]').fill('fixture')
                field.locator('[name=host_key]').fill(key(3))
                assert api.get('/api/ssh-grants/targets/fixture').json()['target'] is None
                page.set_viewport_size({'width':320,'height':850})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert dialog.evaluate('el => el.scrollWidth <= el.clientWidth')
                assert field.locator('button[type=submit]').bounding_box()['height'] >= 44
                page.set_viewport_size({'width':1440,'height':900})
                browser_save(page,'/api/ssh-grants/targets/fixture',field.locator('button[type=submit]'),200,address)
                expect(dialog.locator('[data-grant-copy=config]')).to_have_count(1)
                if screenshots:
                    page.screenshot(path=screenshots/'target-verified.png', animations='disabled')
                assert not api.get('/api/ssh-grants/history').json()['slots']
                dialog.locator('details summary').first.click()
                expect(dialog.locator('pre').last).to_contain_text('[2001:db8::7]:2222')
                page.locator('#grant-close').click()
                page.locator('.title-actions [data-configure-machine]').click()
                page.locator('#machine-dialog [data-edit-assignees]').click()
                page.locator('#assignee-options input[aria-label=Bob]').check()
                assert page.locator('#assignee-grant, #grant-resend').count() == 0
                assert api.get('/api/ssh-grants/history').json()['slots'] == []
                browser_save(page,'/api/machines/fixture/assignees',page.locator('#assignee-save'),200,address)
                expect(page.locator('#assignee-dialog')).not_to_be_visible()
                expect(page.locator('#machine-dialog [data-grant-save-status]')).to_contain_text('已写入 3 把')
                assert not page.locator('#grant-confirm-dialog').is_visible()
                if screenshots:
                    page.screenshot(path=screenshots/'machine-save.png', animations='disabled')
                page.locator('#machine-cancel').click()
                page.locator('[data-grant-machine="fixture"]').click()
                used = dialog.locator('#grant-used-section')
                expect(used.locator('li')).to_have_count(1)
                expect(used.locator('li')).to_contain_text('Bob')
                assert 'Alice' not in used.inner_text()
                row = dialog.locator('.grant-records li').first
                expect(row).to_contain_text('Bob')
                expect(row).to_contain_text('已写入')
                row.locator('[data-grant-inspect]').click()
                expect(row).to_contain_text('尚未确认移除')
                row.locator('[data-grant-removed]').click()
                page.locator('#grant-confirm-submit').click()
                expect(row).to_contain_text('已确认移除')
                if screenshots:
                    dialog.evaluate('el => { el.scrollTop = 0; }')
                    page.screenshot(path=screenshots/'AN-415-machine-history.png', animations='disabled')
                page.locator('#grant-close').click()
                page.locator('#rail-links [data-workspace-allocate]').click()
                page.set_viewport_size({'width':760,'height':900})
                page.locator('#allocation-mobile [data-allocation-edit=fixture]').click()
                editor = page.locator('#allocation-edit-dialog')
                editor.locator(f'[name=person_ids][value="{carol}"]').check()
                editor.locator('[type=submit]').click()
                expect(editor).to_be_hidden()
                assert not api.get(f'/api/ssh-grants/history?person={carol}').json()['slots']
                browser_save(page,'/api/allocations/batch',page.locator('#allocation-save'),200,address)
                expect(page.locator('[data-grant-save-status=canvas]')).to_contain_text('已写入 1 把')
                if screenshots:
                    page.screenshot(path=screenshots/'canvas-save.png', animations='disabled')
                page.locator('#allocation-mobile [data-allocation-edit=fixture]').click()
                editor.locator(f'[name=person_ids][value="{bob}"]').uncheck()
                editor.locator('[type=submit]').click()
                page.locator('#allocation-save').click()
                expect(page.locator('#allocation-save')).to_be_disabled()
                assert len(api.get(f'/api/ssh-grants/history?person={bob}').json()['slots']) == 3
                page.locator('#rail-links [data-workspace-people]').click()
                page.locator(f'#people-page [data-grant-person="{bob}"]').first.click()
                expect(dialog.locator('#grant-used-section .grant-usage-name')).to_have_text('Synthetic Linux')
                if screenshots:
                    page.set_viewport_size({'width':1440,'height':900})
                    page.screenshot(path=screenshots/'AN-415-person-detail.png', animations='disabled')
                page.locator('#grant-close').click()
                page.locator('#rail-links [data-overview]').click()
                page.locator('#overview-tab-machine').click()
                page.locator('#host-rows [data-host="fixture"]').first.click()
                page.locator('#locale-select').select_option('en')
                page.set_viewport_size({'width':320,'height':850})
                page.locator('[data-grant-machine="fixture"]').click()
                expect(dialog).to_contain_text('Confirmed removed')
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert dialog.evaluate('el => el.scrollWidth <= el.clientWidth')
                assert api.get(f'/api/ssh-grants/history?person={bob}').json()['slots'][0]['status'] == 'removed'
                page.locator('#grant-close').click()
                page.locator('#breadcrumb [data-overview]').click()
                page.locator('#overview-tab-machine').click()
                page.locator('[data-people-directory]').click()
                page.locator(f'[data-grant-keys="{bob}"]').click()
                dialog.get_by_label('Paste a single-line SSH public key (.pub)').fill('bad key')
                dialog.locator('#grant-key-form button').click()
                expect(dialog.locator('#grant-error')).to_contain_text('plain public key supported by OpenSSH')
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert dialog.evaluate('el => el.scrollWidth <= el.clientWidth')
                assert not errors, errors
            finally:
                page.close()
    if address:
        print('PASS: TCP non-loopback plain HTTP with native Chromium requests and same-origin JSON headers;'
              ' no credentials; key POST 201, target PUT 200, machine PUT 200, canvas POST 200')
    print('PASS: list and person-detail multi-key editing, both ordinary saves, draft and remove without dispatch, '
          'usage counts and history, unbound failure visibility, manual reconciliation, bilingual/forced-colors/narrow dialogs')


def exercise_timeline_states(page, button, timeline):
    """Exercise loading and pagination at the HTTP boundary with synthetic edge cases."""
    start = 1_796_889_600_000
    hour = 3_600_000
    span = {'id':'first','start':start,'end':start+49*hour}
    active = {'id':'open','start':start+48*hour,'end':None}
    unknown = {'id':'unknown','start':None,'end':start+49*hour}
    older = [{'at':start,'type':'assigned','span':span},{'at':start-hour,'type':'delivered'}]
    first = [{'at':item['end'],'type':'released','span':item} for item in [span,unknown]]
    first += [{'at':active['start'],'type':'assigned','span':active}]
    first += [{'at':start+47*hour,'type':'delivered'}]*3
    first += [{'at':start+46*hour-i*60_000,'type':'delivered'} for i in range(44)]
    bounds = {'oldest_at':older[-1]['at'],'latest_at':first[0]['at'],'undated_open':True}
    cursor = f"{first[-1]['at']}:2:1"
    captured = []
    pattern = '**/api/ssh-grants/usage/timeline?*'
    page.route(pattern, lambda route: captured.append(route))
    try:
        status = timeline.locator('#grant-timeline-state')
        retry = timeline.locator('#grant-timeline-older')
        events = timeline.locator('#grant-timeline-list li')
        chart = timeline.locator('#grant-timeline-chart')
        button.press('Enter')
        expect(status).to_contain_text('正在加载')
        expect(timeline.locator('#grant-timeline-list')).to_have_attribute('aria-busy','true')
        assert len(captured) == 1
        captured.pop().fulfill(status=503,json={'detail':{'code':'failed'}})
        expect(timeline.get_by_role('alert')).to_contain_text('无法加载')
        expect(retry).to_have_text('重试加载')
        retry.click()
        expect(status).to_contain_text('正在加载')
        captured.pop().fulfill(json={**bounds,'events':first,'next_before':cursor})
        expect(events).to_have_count(50)
        expect(events.first).to_be_focused()
        expect(status).to_contain_text('还有更早的记录')
        expect(chart.locator('.grant-axis-span.closed.clipped-start')).to_have_count(1)
        expect(chart.locator('.grant-axis-span.unknown.instant')).to_have_count(1)
        expect(chart.locator('.grant-axis-track:has(.grant-axis-span)')).to_have_count(3)
        expect(chart.locator('.grant-axis-write[data-count="3"]')).to_have_count(1)
        expect(timeline.locator('#grant-timeline-undated')).to_be_visible()
        assert sum('下发公钥' in text for text in events.all_text_contents()) == 47
        page.set_viewport_size({'width':320,'height':850})
        expect(chart).to_be_hidden()
        retry.press('Enter')
        expect(status).to_contain_text('正在加载')
        request = captured.pop()
        assert parse_qs(urlsplit(request.request.url).query)['before'] == [cursor]
        request.fulfill(status=503,json={'detail':{'code':'failed'}})
        expect(retry).to_have_text('重试加载')
        expect(events).to_have_count(50)
        retry.press('Enter')
        expect(status).to_contain_text('正在加载')
        request = captured.pop()
        assert parse_qs(urlsplit(request.request.url).query)['before'] == [cursor]
        request.fulfill(json={**bounds,'events':older,'next_before':None})
        expect(events).to_have_count(52)
        expect(events.nth(50)).to_be_focused()
        expect(retry).to_be_hidden()
        expect(status).to_contain_text('52')
        page.keyboard.press('Escape')
        expect(button).to_be_focused()

        button.click()
        expect(status).to_contain_text('正在加载')
        captured.pop().fulfill(json={'oldest_at':None,'latest_at':None,'events':[],
                                    'next_before':None,'undated_open':False})
        expect(status).to_contain_text('没有返回')
        expect(chart).to_be_hidden()
        expect(events).to_have_count(0)
        timeline.locator('#grant-timeline-close').click()
        expect(button).to_be_focused()
    finally:
        page.unroute(pattern)


def exercise_managed(browser, screenshots=None):
    with TemporaryDirectory() as temporary:
        host = 'managed-fixture.invalid'
        node = Machine(id='fixture',name='Synthetic managed Linux',mode='ssh',ssh_alias=host,
                       ssh_user='fixture',ssh_auth_mode='managed',expected_host_id='a'*32)
        config = Config(data_dir=Path(temporary),machines=(node,))
        assigned_at = int(datetime(2026,12,10,1,tzinfo=timezone.utc).timestamp()*1000)
        clock = [assigned_at]
        monitor = Monitor(config,clock=lambda:clock[0])
        monitor.start_sampler = lambda _node: None
        monitor.history.prepare()
        with monitor.history.connect() as db:
            db.execute('INSERT INTO machine_observations VALUES (?,?,?,?,?)',
                       (node.history_key,'aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa','host',None,monitor.clock()))
        monitor.history.close()
        checks = []

        async def mock_ssh(_monitor, target, **options):
            assert (target['host'], target['port'], target['account']) == (host,22,'fixture')
            checks.append(options)
            if options.get('verify_endpoint'):
                assert 'key' not in options
                return {'state':'observed','platform':False,'external':True}
            assert options['key'] == key(1)
            clock[0] += 60_000
            return {'state':'written','platform':True,'external':False}

        monitor.ssh_grants.ssh = mock_ssh
        with TestClient(create_app(config,monitor=monitor),base_url=ORIGIN,client=('127.0.0.1',50000)) as api:
            monitor.managed_ssh.remember(HostKey.parse(host,*key(3).split()))
            alice = api.post('/api/people',json={'name':'Alice'}).raise_for_status().json()['id']
            api.post(f'/api/ssh-grants/keys/{alice}',json={'public_key':key(1)}).raise_for_status()
            page, errors = open_api_page(browser,api,has_touch=True)
            try:
                page.set_default_timeout(7000)
                page.set_viewport_size({'width':1440,'height':900})
                page.locator('#locale-select').select_option('en')
                page.locator('#overview-tab-machine').click()
                page.locator('#host-rows [data-host="fixture"]').first.click()
                page.locator('[data-grant-machine="fixture"]').click()
                dialog = page.locator('#grant-dialog')
                expect(dialog).to_contain_text('On the first assignment')
                assert dialog.locator('#grant-resend, #grant-target-form, [role=switch], [aria-pressed], [name=verified]').count() == 0
                assert api.get('/api/ssh-grants/targets/fixture').json()['target'] is None and not checks
                page.set_viewport_size({'width':320,'height':850})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert dialog.evaluate('el => el.scrollWidth <= el.clientWidth')
                page.set_viewport_size({'width':1440,'height':900})
                page.locator('#grant-close').click()
                page.locator('.title-actions [data-configure-machine]').click()
                page.locator('#machine-dialog [data-edit-assignees]').click()
                page.locator('#assignee-options input[aria-label=Alice]').check()
                page.locator('#assignee-save').click()
                expect(page.locator('#machine-dialog [data-grant-save-status]')).to_contain_text('Written (1)')
                assert len(checks) == 2 and checks[0]['verify_endpoint']
                assert not page.locator('#grant-confirm-dialog').is_visible()
                machine_usage = '/api/ssh-grants/usage?source=fixture'
                person_usage = f'/api/ssh-grants/usage?person={alice}'
                first, = api.get(machine_usage).raise_for_status().json()['pairs']
                assert first['last_delivered_at'] == clock[0] and first['last_released_at'] is None

                clock[0] = assigned_at+9*3_600_000
                released_at = clock[0]
                page.locator('#machine-dialog [data-edit-assignees]').click()
                page.locator('#assignee-options input[aria-label=Alice]').uncheck()
                page.locator('#assignee-save').click()
                expect(page.locator('#assignee-dialog')).to_be_hidden()
                clock[0] = assigned_at+24*3_600_000
                page.locator('#machine-dialog [data-edit-assignees]').click()
                page.locator('#assignee-options input[aria-label=Alice]').check()
                page.locator('#assignee-save').click()
                expect(page.locator('#machine-dialog [data-grant-save-status]')).to_contain_text('not resent')
                assert len(checks) == 2
                left, = api.get(person_usage).raise_for_status().json()['pairs']
                right, = api.get(machine_usage).raise_for_status().json()['pairs']
                assert left == right and left['last_delivered_at'] == first['last_delivered_at']
                assert left['last_released_at'] == released_at

                query = f"/api/ssh-grants/usage/timeline?machine={left['machine_key']}&person={alice}&limit=2"
                partial = api.get(query).raise_for_status().json()
                older = api.get(query+'&before='+partial['next_before']).raise_for_status().json()
                assert [row['type'] for row in partial['events']+older['events']] == [
                    'assigned','released','delivered','assigned']
                assert older['next_before'] is None

                page.locator('#machine-cancel').click()
                page.locator('#locale-select').select_option('zh-CN')
                page.locator('[data-grant-machine="fixture"]').click()
                usage = dialog.locator('#grant-used-section li')
                expect(usage).to_contain_text('最近下发')
                expect(usage).to_contain_text('最近释放')
                machine_times = usage.locator('time').evaluate_all("els => els.map(el => el.dateTime)")
                expect(usage.locator('time')).to_have_count(2)
                button = usage.locator('[data-grant-timeline]')
                if screenshots:
                    page.screenshot(path=screenshots/'AN-417-machine-entry.png', animations='disabled')
                button.press('Enter')
                timeline = page.locator('#grant-timeline-dialog')
                expect(timeline.locator('h2')).to_be_focused()
                expect(timeline).to_contain_text('释放分配不会撤销 SSH 公钥')
                expect(timeline.locator('#grant-timeline-range')).to_contain_text('已记录日期范围')
                entries = timeline.locator('#grant-timeline-list li')
                expect(entries).to_have_count(4)
                assert entries.evaluate_all('els => els.map(el => el.dataset.eventType)') == [
                    'assigned','released','delivered','assigned']
                machine_events = entries.all_text_contents()
                chart = timeline.locator('#grant-timeline-chart')
                expect(chart).to_be_visible()
                expect(chart.locator('.grant-axis-span.closed')).to_have_count(1)
                expect(chart.locator('.grant-axis-span.open')).to_have_count(1)
                expect(chart.locator('.grant-axis-write[data-count="1"]')).to_have_count(1)
                def position(selector):
                    return chart.locator(selector).evaluate("""el => [
                    parseFloat(el.style.getPropertyValue('--left')),
                    parseFloat(el.style.getPropertyValue('--width'))]""")
                closed, width = position('.grant-axis-span.closed')
                delivery = position('.grant-axis-write')[0]
                active = position('.grant-axis-span.open')[0]
                assert closed < delivery < closed+width < active
                assert abs((delivery-closed) / width - 1/540) < .00001  # 1 min / 9 h
                machine_chart = chart.inner_html()
                if screenshots:
                    page.screenshot(path=screenshots/'AN-417-timeline-wide.png', animations='disabled')
                page.keyboard.press('Escape')
                expect(button).to_be_focused()
                page.locator('#grant-close').click()
                page.locator('#rail-links [data-workspace-people]').click()
                page.locator(f'#people-page [data-grant-person="{alice}"]').first.click()
                expect(usage.locator('time')).to_have_count(2)
                assert usage.locator('time').evaluate_all("els => els.map(el => el.dateTime)") == machine_times
                if screenshots:
                    page.screenshot(path=screenshots/'AN-417-person-entry.png', animations='disabled')
                button.click()
                expect(entries).to_have_count(4)
                assert entries.all_text_contents() == machine_events
                assert chart.inner_html() == machine_chart
                for width in (1440,975,850,730,515,390,320):
                    page.set_viewport_size({'width':width,'height':850})
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    assert timeline.evaluate('el => el.scrollWidth <= el.clientWidth')
                expect(chart).to_be_hidden()
                expect(entries).to_have_count(4)
                close = timeline.locator('#grant-timeline-close')
                assert min(close.bounding_box()[d] for d in ('width','height')) >= 44
                if screenshots:
                    page.set_viewport_size({'width':390,'height':850})
                    page.screenshot(path=screenshots/'AN-417-timeline-narrow.png', animations='disabled')
                close.click()
                expect(button).to_be_focused()
                assert min(button.bounding_box()[d] for d in ('width','height')) >= 44
                page.set_viewport_size({'width':850,'height':850})
                page.evaluate("document.documentElement.style.fontSize = '200%'")
                button.press('Enter')
                expect(entries).to_have_count(4)
                expect(chart).to_be_hidden()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert timeline.evaluate('el => el.scrollWidth <= el.clientWidth')
                page.keyboard.press('Escape')
                expect(button).to_be_focused()
                page.evaluate("document.documentElement.style.fontSize = ''")
                page.set_viewport_size({'width':1440,'height':900})
                exercise_timeline_states(page,button,timeline)
                page.locator('#grant-close').click()
                page.locator('#locale-select').select_option('en')
                page.locator(f'#people-page [data-grant-person="{alice}"]').first.click()
                button.press('Enter')
                expect(entries).to_have_count(4)
                expect(entries.first).to_contain_text('Assigned')
                page.emulate_media(forced_colors='active',contrast='more',reduced_motion='reduce')
                page.set_viewport_size({'width':1440,'height':900})
                expect(chart).to_be_visible()
                point = chart.locator('.grant-axis-write i')
                assert point.evaluate("""el => {
                  const css = getComputedStyle(el);
                  return css.borderTopStyle === 'solid' && css.borderTopColor !== css.backgroundColor;
                }""")
                assert chart.locator('.grant-axis-span.open').evaluate(
                    'el => getComputedStyle(el).borderTopStyle') == 'dashed'
                page.keyboard.press('Tab')
                expect(close).to_be_focused()
                assert close.evaluate("""el => {
                  const css = getComputedStyle(el);
                  return el.matches(':focus-visible') && css.outlineWidth === '3px' && css.outlineOffset === '3px';
                }""")
                if screenshots:
                    page.screenshot(path=screenshots/'AN-417-timeline-forced-colors.png', animations='disabled')
                for width in (1440,975,850,730,515,390,320):
                    page.set_viewport_size({'width':width,'height':850})
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    assert timeline.evaluate('el => el.scrollWidth <= el.clientWidth')
                page.set_viewport_size({'width':850,'height':850})
                page.evaluate("document.documentElement.style.fontSize = '200%'")
                expect(chart).to_be_hidden()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), page.evaluate("""() =>
                    [...document.querySelectorAll('body *')].filter(el => el.getBoundingClientRect().right > innerWidth + 1)
                      .slice(0,15).map(el => [el.tagName, el.id, el.className, el.getBoundingClientRect().right])""")
                assert timeline.evaluate('el => el.scrollWidth <= el.clientWidth')
                expect(entries).to_have_count(4)
                page.keyboard.press('Escape')
                expect(button).to_be_focused()
                assert not errors, errors
            finally:
                page.close()
    print('PASS: managed first save, both entrances and proportional timeline, narrow and 200% lists, keyboard and forced colors')
    print('PASS: loading, errors and retry, empty and unknown history, grouped writes, overlap and 52-event pagination')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--browser')
    parser.add_argument('--screenshots', type=Path)
    parser.add_argument('--http-address', type=IPv4Address,
                        help='local non-loopback private IPv4 for a native TCP browser test')
    args = parser.parse_args()
    address = args.http_address
    if address and (not address.is_private or address.is_loopback or address.is_unspecified):
        parser.error('--http-address requires a local non-loopback private IPv4')
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        with p.chromium.launch(executable_path=args.browser,args=['--no-proxy-server'] if address else []) as browser:
            exercise(browser,args.screenshots,str(address) if address else None)
            exercise_managed(browser,args.screenshots)
