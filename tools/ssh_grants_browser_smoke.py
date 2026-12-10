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
from wattline.service import Monitor
from wattline.ssh_grants import KEY_PREFIX


def key(n):
    return 'ssh-ed25519 '+base64.b64encode(KEY_PREFIX+bytes([n])*32).decode()


def exercise(browser):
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
            alice,bob = [api.post('/api/people',json={'name':name}).json()['id'] for name in ('Alice','Bob')]
            api.post('/api/ssh-grants/keys/'+str(alice),json={'public_key':key(1)}).raise_for_status()
            api.put('/api/machines/fixture/assignees',json={'person_ids':[alice]}).raise_for_status()
            page, errors = open_api_page(browser,api,has_touch=True)
            try:
                page.set_default_timeout(7000)
                expect(page.locator('[data-grant-history]')).to_be_visible(timeout=7000)
                page.locator('#rail-links [data-workspace-people]').click()
                people_page = page.locator('#people-page')
                person_action = people_page.locator(f'[data-grant-person="{bob}"]')
                expect(person_action).to_contain_text('0')
                person_action.click()
                expect(page.locator('#grant-dialog')).to_contain_text('Bob')
                page.locator('#grant-close').click()
                expect(page.locator('#grant-dialog')).not_to_be_visible()
                page.locator('#rail-links [data-overview]').click()
                page.locator('#overview-tab-machine').click()
                page.locator('[data-people-directory]').click()
                page.locator(f'[data-grant-person="{bob}"]').click()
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
                expect(dialog.locator('[data-grant-switch]')).to_have_count(1)
                page.set_viewport_size({'width':320,'height':850})
                page.emulate_media(forced_colors='active',contrast='more',reduced_motion='reduce')
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert dialog.evaluate('el => el.scrollWidth <= el.clientWidth')
                assert dialog.locator('#grant-key-form button').bounding_box()['height'] >= 44
                page.keyboard.press('Escape')
                expect(page.locator(f'[data-grant-person="{bob}"]')).to_be_focused()
                page.locator('#people-close').click()
                page.emulate_media(forced_colors='none',contrast='no-preference',reduced_motion='no-preference')
                page.set_viewport_size({'width':1440,'height':900})
                page.locator('#host-rows [data-host="fixture"]').first.click()
                page.locator('.title-actions [data-configure-machine]').click()
                page.locator('#machine-dialog [data-edit-assignees]').click()
                page.locator('#assignee-options input[aria-label=Bob]').check()
                # Unbound target does not prevent ordinary assignment and does not create a job.
                page.locator('#assignee-grant').click()
                expect(page.locator('#assignee-error')).to_contain_text('请先核验')
                page.locator('#assignee-cancel').click()
                page.locator('#machine-cancel').click()
                page.locator('[data-grant-machine="fixture"]').click()
                field = dialog.locator('#grant-target-form')
                field.locator('[name=host]').fill('2001:db8::7')
                field.locator('[name=port]').fill('2222')
                field.locator('[name=account]').fill('fixture')
                field.locator('[name=host_key]').fill(key(3))
                assert field.locator('[name=enabled]').count() == 0
                field.locator('[name=verified]').check()
                field.locator('button[type=submit]').click()
                expect(dialog.locator('[data-grant-copy=config]')).to_have_count(1)
                dialog.locator('details summary').first.click()
                expect(dialog.locator('pre').last).to_contain_text('[2001:db8::7]:2222')
                page.locator('#grant-close').click()
                page.locator('.title-actions [data-configure-machine]').click()
                page.locator('#machine-dialog [data-edit-assignees]').click()
                page.locator('#assignee-options input[aria-label=Bob]').check()
                page.locator('#assignee-grant').click()
                expect(page.locator('#grant-confirm-body li')).to_have_count(1)
                expect(page.locator('#grant-confirm-body li')).to_contain_text('Bob')
                page.locator('#grant-confirm-cancel').click()
                assert api.get('/api/ssh-grants/history').json()['slots'] == []
                page.locator('#assignee-grant').click()
                page.locator('#grant-confirm-submit').click()
                expect(page.locator('#assignee-dialog')).not_to_be_visible()
                page.locator('#machine-cancel').click()
                page.locator('[data-grant-machine="fixture"]').click()
                row = dialog.locator('.grant-records li').first
                expect(row).to_contain_text('Bob')
                expect(row).to_contain_text('已写入')
                row.locator('[data-grant-inspect]').click()
                expect(row).to_contain_text('尚未确认移除')
                row.locator('[data-grant-removed]').click()
                page.locator('#grant-confirm-submit').click()
                expect(row).to_contain_text('已确认移除')
                page.locator('#grant-close').click()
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
                page.locator(f'[data-grant-person="{bob}"]').click()
                dialog.get_by_label('Paste a single-line SSH public key (.pub)').fill('bad key')
                dialog.locator('#grant-key-form button').click()
                expect(dialog.locator('#grant-error')).to_contain_text('plain public key supported by OpenSSH')
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert dialog.evaluate('el => el.scrollWidth <= el.clientWidth')
                assert not errors, errors
            finally:
                page.close()
    print('PASS: RSA paste (no upload) and bilingual invalid-key feedback, target binding, '
          'cancel/confirm exact preview, real HTTP queue with mocked SSH, '
          'manual reconciliation, bilateral history, connection template, narrow bilingual and forced-colors dialogs')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--browser')
    args = parser.parse_args()
    with sync_playwright() as p:
        with p.chromium.launch(executable_path=args.browser) as browser:
            exercise(browser)
