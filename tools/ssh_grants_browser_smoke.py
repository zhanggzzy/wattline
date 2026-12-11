"""Exercise the SSH grant UI against synthetic in-process HTTP and SQLite."""
import argparse
import base64
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from resource_browser_smoke import open_api_page, ORIGIN
from wattline.app import create_app
from wattline.config import Config, Machine
from wattline.managed_ssh import HostKey
from wattline.service import Monitor
from wattline.ssh_grants import KEY_PREFIX


def key(n):
    return 'ssh-ed25519 '+base64.b64encode(KEY_PREFIX+bytes([n])*32).decode()


def exercise(browser, screenshots=None):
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
        with TestClient(create_app(config,monitor=monitor),base_url=ORIGIN,client=('127.0.0.1',50000)) as api:
            alice,bob,carol = [api.post('/api/people',json={'name':name}).json()['id']
                               for name in ('Alice','Bob','Carol')]
            api.post('/api/ssh-grants/keys/'+str(carol),json={'public_key':key(7)}).raise_for_status()
            api.post('/api/ssh-grants/keys/'+str(alice),json={'public_key':key(1)}).raise_for_status()
            api.put('/api/machines/fixture/assignees',json={'person_ids':[alice]}).raise_for_status()
            page, errors = open_api_page(browser,api,has_touch=True)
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
                dialog.locator('#grant-key-form button').click()
                expect(dialog.locator('[data-grant-switch]')).to_have_count(1)
                if screenshots:
                    page.screenshot(path=screenshots/'AN-415-people-list-editor.png', animations='disabled')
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
                field.locator('button[type=submit]').click()
                expect(dialog.locator('[data-grant-copy=config]')).to_have_count(1)
                assert not api.get('/api/ssh-grants/history').json()['slots']
                dialog.locator('details summary').first.click()
                expect(dialog.locator('pre').last).to_contain_text('[2001:db8::7]:2222')
                page.locator('#grant-close').click()
                page.locator('.title-actions [data-configure-machine]').click()
                page.locator('#machine-dialog [data-edit-assignees]').click()
                page.locator('#assignee-options input[aria-label=Bob]').check()
                assert page.locator('#assignee-grant, #grant-resend').count() == 0
                assert api.get('/api/ssh-grants/history').json()['slots'] == []
                page.locator('#assignee-save').click()
                expect(page.locator('#assignee-dialog')).not_to_be_visible()
                expect(page.locator('#machine-dialog [data-grant-save-status]')).to_contain_text('已写入 3 把')
                assert not page.locator('#grant-confirm-dialog').is_visible()
                if screenshots:
                    page.screenshot(path=screenshots/'AN-415-machine-save.png', animations='disabled')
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
                with page.expect_response(lambda response: '/api/allocations/batch' in response.url) as saved:
                    page.locator('#allocation-save').click()
                assert saved.value.status == 200
                expect(page.locator('[data-grant-save-status=canvas]')).to_contain_text('已写入 1 把')
                if screenshots:
                    page.screenshot(path=screenshots/'AN-415-canvas-save.png', animations='disabled')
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
    print('PASS: list and person-detail multi-key editing, both ordinary saves, draft and remove without dispatch, '
          'usage counts and history, unbound failure visibility, manual reconciliation, bilingual/forced-colors/narrow dialogs')


def exercise_managed(browser, screenshots=None):
    with TemporaryDirectory() as temporary:
        host = 'managed-fixture.invalid'
        node = Machine(id='fixture',name='Synthetic managed Linux',mode='ssh',ssh_alias=host,
                       ssh_user='fixture',ssh_auth_mode='managed',expected_host_id='a'*32)
        config = Config(data_dir=Path(temporary),machines=(node,))
        clock = [1_800_000_000_000]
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

                clock[0] += 60_000
                released_at = clock[0]
                page.locator('#machine-dialog [data-edit-assignees]').click()
                page.locator('#assignee-options input[aria-label=Alice]').uncheck()
                page.locator('#assignee-save').click()
                expect(page.locator('#assignee-dialog')).to_be_hidden()
                clock[0] += 60_000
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
                button.click()
                timeline = page.locator('#grant-timeline-dialog')
                expect(timeline).to_contain_text('释放分配不会撤销 SSH 公钥')
                expect(timeline.locator('#grant-timeline-range')).to_contain_text('已记录日期范围')
                entries = timeline.locator('#grant-timeline-list li')
                expect(entries).to_have_count(4)
                assert entries.evaluate_all('els => els.map(el => el.dataset.eventType)') == [
                    'assigned','released','delivered','assigned']
                machine_events = entries.all_text_contents()
                if screenshots:
                    page.screenshot(path=screenshots/'AN-415-shared-timeline.png', animations='disabled')
                page.keyboard.press('Escape')
                expect(button).to_be_focused()
                page.locator('#grant-close').click()
                page.locator('#rail-links [data-workspace-people]').click()
                page.locator(f'#people-page [data-grant-person="{alice}"]').first.click()
                expect(usage.locator('time')).to_have_count(2)
                assert usage.locator('time').evaluate_all("els => els.map(el => el.dateTime)") == machine_times
                usage.locator('[data-grant-timeline]').click()
                expect(entries).to_have_count(4)
                assert entries.all_text_contents() == machine_events
                page.set_viewport_size({'width':320,'height':850})
                assert timeline.evaluate('el => el.scrollWidth <= el.clientWidth')
                assert not errors, errors
            finally:
                page.close()
    print('PASS: managed first save and shared dated timeline from both sides, two assignments / one release / one delivery')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--browser')
    parser.add_argument('--screenshots', type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        with p.chromium.launch(executable_path=args.browser) as browser:
            exercise(browser,args.screenshots)
            exercise_managed(browser,args.screenshots)
