"""Verify planning routes and legacy chart navigation through the in-process API."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from resource_browser_smoke import open_api_page, ORIGIN
from wattline.app import create_app
from wattline.config import Config, Machine
from wattline.resources import update_alerts
from wattline.service import Monitor

NOW = 1_790_000_000_000


def check_schedule(browser):
    with TemporaryDirectory() as temporary:
        clock = [NOW - 3_600_000]
        machines = tuple(Machine(id=id, name=name, mode='ssh', ssh_alias=id+'.invalid',
                                 expected_host_id=key*32, enabled=False, require_gpu=True)
                         for id,name,key in (('fixture','Compute Fixture','a'),('other','Other Fixture','b')))
        config = Config(data_dir=Path(temporary), archive_timezone='Asia/Shanghai', machines=machines)
        monitor = Monitor(config, clock=lambda:clock[0])
        with TestClient(create_app(config,monitor=monitor),base_url=ORIGIN) as client:
            people = [client.post('/api/people',json={'name':name}).json()['id']
                      for name in ('Person  One','Person Two')]
            clock[0] += 300_000
            client.put('/api/machines/fixture/assignees',json={'person_ids':people}).raise_for_status()
            with monitor.history.connect() as db:
                update_alerts(db,'fixture','gpu','Compute Fixture',clock[0]+60_000,
                              {'collection':('critical','synthetic fault')},{},None)
            clock[0] = NOW
            page, errors = open_api_page(browser,client)
            try:
                page.locator('[data-workspace-schedule]').click()
                expect(page.locator('#schedule-state')).to_contain_text('Asia/Shanghai')
                page.locator('#schedule-period').select_option('day')
                expect(page.locator('.schedule-lane .schedule-block')).to_have_count(2)
                expect(page.locator('.schedule-anomaly .critical')).to_have_count(1)
                assert page.locator('.schedule-lane .schedule-block').first.bounding_box()['width'] > 0
                page.locator('#schedule-view').click()
                expect(page.locator('.schedule-semantic table')).to_be_visible()
                assert 'Person  One' in page.locator('.schedule-spans').first.text_content()
                for width in (390,320):
                    page.set_viewport_size({'width':width,'height':900})
                    expect(page.locator('.schedule-semantic table')).to_be_visible()
                    assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
                    assert page.locator('.schedule-device').first.bounding_box()['height'] >= 44
                page.locator('#schedule-period').select_option('custom')
                page.locator('[name=first]').fill('2026-09-01')
                page.locator('[name=last]').fill('2026-09-03')
                page.locator('#schedule-apply').click()
                expect(page.locator('#schedule-state')).to_contain_text('未追踪')
                expect(page.locator('.schedule-spans li')).to_have_count(0)
                page.get_by_role('button',name='Compute Fixture',exact=True).filter(
                    visible=True).first.click()
                expect(page.locator('#page-heading')).to_have_text('Compute Fixture')
                expect(page.locator('canvas').first).to_be_visible()
                assert page.url.endswith('#device/fixture')
                assert not errors, errors
            finally:
                page.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    args = parser.parse_args()
    with sync_playwright() as p:
        with p.chromium.launch(executable_path=args.browser) as browser:
            check_schedule(browser)
            print('PASS: live API timetable, parallel lanes, independent anomaly, pre-tracking dates, narrow cards and existing detail charts')
