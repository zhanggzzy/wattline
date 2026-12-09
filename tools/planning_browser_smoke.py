"""Verify planning routes and legacy chart navigation through the in-process API."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from resource_browser_smoke import open_api_page, ORIGIN, OUT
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
                expect(page.locator('.page-title .eyebrow')).to_contain_text('使用安排')
                assert page.locator('meta[name="text-scale"][content="scale"]').count() == 1
                schedule_select = page.locator('#schedule-period').evaluate(
                    "el => ({radius: getComputedStyle(el).borderTopLeftRadius, height: el.getBoundingClientRect().height})")
                assert schedule_select['radius'] == '8px' and schedule_select['height'] >= 44, schedule_select
                page.locator('#schedule-period').select_option('day')
                expect(page.locator('.schedule-lane .schedule-block')).to_have_count(2)
                expect(page.locator('.schedule-anomaly .critical')).to_have_count(1)
                assert page.locator('.schedule-lane .schedule-block').first.bounding_box()['width'] > 0
                # Verify 850px expanded-sidebar schedule keeps usable track at 100% and auto-switches to cards at 200% root text scale.
                page.set_viewport_size({'width':850,'height':900})
                expect(page.locator('.schedule-grid')).to_be_visible()
                panel_box = page.locator('#schedule-panel').bounding_box()
                track_box = page.locator('.schedule-tracks').first.bounding_box()
                assert track_box['width'] >= 160 and track_box['x'] + track_box['width'] <= panel_box['x'] + panel_box['width'] + 1, (panel_box, track_box)
                page.evaluate("document.documentElement.style.fontSize = '32px'")
                expect(page.locator('.schedule-grid')).to_be_hidden()
                expect(page.locator('.schedule-semantic table')).to_be_visible()
                assert 'Person  One' in page.locator('.schedule-spans').first.text_content()
                assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
                page.evaluate("document.documentElement.style.fontSize = ''")
                page.set_viewport_size({'width':1440,'height':1000})
                page.locator('#schedule-view').click()
                expect(page.locator('.schedule-semantic table')).to_be_visible()
                assert 'Person  One' in page.locator('.schedule-spans').first.text_content()
                for width in (390,320):
                    page.set_viewport_size({'width':width,'height':900})
                    expect(page.locator('.schedule-semantic table')).to_be_visible()
                    assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
                    assert page.locator('.schedule-device').first.bounding_box()['height'] >= 44
                    caption_box = page.locator('.schedule-semantic caption').bounding_box()
                    assert caption_box['width'] <= 2 and caption_box['height'] <= 2, caption_box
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


def tag_geometry(tag, text):
    expect(tag.locator('.alloc-tag-name')).to_have_text(text)
    return tag.evaluate("""tag => {
        const label = tag.querySelector('.alloc-tag-name');
        const frame = tag.getBoundingClientRect();
        const button = tag.querySelector('.alloc-detach').getBoundingClientRect();
        // Measure rendered text runs, including nested chipName spans, not the label box.
        const walker = document.createTreeWalker(label, NodeFilter.SHOW_TEXT);
        const range = document.createRange();
        const lines = [];
        for (let node = walker.nextNode(); node; node = walker.nextNode()) {
            range.selectNodeContents(node);
            for (const {left, right, top, bottom, width, height} of range.getClientRects()) {
                if (!width || !height) continue;
                const line = lines.find(line => Math.abs(line.top - top) < 1);
                if (line) {
                    line.left = Math.min(line.left, left);
                    line.right = Math.max(line.right, right);
                    line.bottom = Math.max(line.bottom, bottom);
                } else {
                    lines.push({left, right, top, bottom});
                }
            }
        }
        if (!lines.length) throw new Error('No rendered tag text');
        const top = Math.min(...lines.map(line => line.top));
        const bottom = Math.max(...lines.map(line => line.bottom));
        return {
            xOffsets: lines.map(line => (line.left + line.right - frame.left - frame.right) / 2),
            yOffset: (top + bottom - button.top - button.bottom) / 2,
            fits: top >= frame.top && bottom <= frame.bottom &&
                lines.every(line => line.left >= frame.left && line.right <= button.left),
            width: button.width, height: button.height,
        };
    }""")


def assert_centered(geometry, minimum=24):
    assert max(map(abs, geometry['xOffsets'])) <= 1, geometry
    assert abs(geometry['yOffset']) <= 1 and geometry['fits'], geometry
    assert min(geometry['width'], geometry['height']) >= minimum, geometry


def check_canvas(browser):
    with TemporaryDirectory() as temporary:
        clock = [NOW-60_000]
        machines = tuple(Machine(id=id,name=name,mode='ssh',ssh_alias=id+'.invalid',expected_host_id=key*32,enabled=False)
                         for id,name,key in [('fixture','Compute Fixture','a'),('other','Other Fixture','b')])
        config = Config(data_dir=Path(temporary),machines=machines)
        monitor = Monitor(config,clock=lambda:clock[0])
        with TestClient(create_app(config,monitor=monitor),base_url=ORIGIN) as client:
            def make(endpoint, name):
                return client.post(endpoint,json={'name':name}).json()['id']
            room1,room2 = [make('/api/rooms',name) for name in ('Room One','Room Two')]
            ca,cb = [make('/api/clusters',name) for name in ('Cluster A','Cluster B')]
            p1,p2 = [make('/api/people',name) for name in ('Person One','Person Two')]
            client.put('/api/resources/fixture/room',json={'room_id':room1}).raise_for_status()
            client.put('/api/resources/other/room',json={'room_id':room2}).raise_for_status()
            client.put('/api/machines/fixture/assignees',json={'person_ids':[p1]}).raise_for_status()
            note = client.post('/api/tasks',json={'title':'Fixture Note','owner_person_id':p2}).json()
            coords = {
              'room:'+room1:dict(x=30,y=30,w=290,h=310),'room:'+room2:dict(x=345,y=30,w=305,h=310),
              'cluster:'+ca:dict(x=340,y=44,w=210,h=160),'cluster:'+cb:dict(x=365,y=70,w=250,h=170),
              'machine:fixture':dict(x=60,y=135,w=208,h=140),'machine:other':dict(x=415,y=222,w=208,h=140),
            }
            clock[0] = NOW
            browser_page, errors = open_api_page(browser,client)
            page = browser_page
            page.set_viewport_size({'width':1440,'height':1050})
            page.evaluate("(coords) => localStorage.setItem('wattline.allocate.layout.v1',JSON.stringify(coords))",coords)
            page.reload()
            try:
                page.locator('[data-workspace-allocate]').click()
                expect(page.locator('.page-title .eyebrow')).to_contain_text('分配画布')
                expect(page.locator('#allocation-stage [data-machine-target=fixture]')).to_have_count(1)
                expect(page.locator('.allocation-cluster')).to_have_count(2)
                expect(page.locator('.allocation-room').first).to_have_css('border-top-style','solid')
                expect(page.locator('.allocation-cluster').first).to_have_css('border-top-style','dashed')
                page.wait_for_function('allocation.tasks.length === 1')
                expect(page.locator('#allocation-stage .alloc-tag').first).to_be_visible()
                tag_box = page.locator('#allocation-stage .alloc-tag').first.bounding_box()
                detach_box = page.locator('#allocation-stage .alloc-tag .alloc-detach').first.bounding_box()
                assert tag_box['height'] < 36, tag_box
                assert detach_box['width'] >= 24 and detach_box['height'] >= 24, detach_box
                pressed_bg = page.locator('#allocation-lines').evaluate('el => getComputedStyle(el).backgroundColor')
                unpressed_bg = page.locator('#allocation-lock').evaluate('el => getComputedStyle(el).backgroundColor')
                assert pressed_bg != unpressed_bg, (pressed_bg, unpressed_bg)
                page.emulate_media(forced_colors='active')
                page.evaluate('document.activeElement?.blur()')
                pool_active = page.locator('#allocation-pool-people')
                pool_active_fc = pool_active.evaluate(
                    'el => { const cs = getComputedStyle(el); return {focusVisible: el.matches(":focus-visible"), outline: cs.outlineStyle, outlineWidth: cs.outlineWidth, outlineOffset: cs.outlineOffset, border: cs.borderTopStyle, borderWidth: cs.borderTopWidth}; }')
                pool_inactive_fc = page.locator('#allocation-pool-tasks').evaluate(
                    'el => { const cs = getComputedStyle(el); return {outline: cs.outlineStyle, borderWidth: cs.borderTopWidth}; }')
                assert not pool_active_fc['focusVisible'] and pool_active_fc['outline'] == 'none' and pool_active_fc['border'] == 'solid' and pool_active_fc['borderWidth'] == '2px', pool_active_fc
                assert pool_inactive_fc['outline'] == 'none' and pool_inactive_fc['borderWidth'] == '0px', pool_inactive_fc
                page.locator('#allocation-dock [data-workspace-manage]').focus()
                page.keyboard.press('Tab')
                expect(pool_active).to_be_focused()
                pool_focused_fc = pool_active.evaluate(
                    'el => { const cs = getComputedStyle(el); return {focusVisible: el.matches(":focus-visible"), outline: cs.outlineStyle, outlineWidth: cs.outlineWidth, outlineOffset: cs.outlineOffset, border: cs.borderTopStyle, borderWidth: cs.borderTopWidth}; }')
                assert pool_focused_fc['focusVisible'] and pool_focused_fc['border'] == 'solid' and pool_focused_fc['borderWidth'] == '2px' and pool_focused_fc['outline'] == 'solid' and pool_focused_fc['outlineWidth'] == '3px' and pool_focused_fc['outlineOffset'] == '3px', pool_focused_fc
                page.emulate_media(forced_colors='none')
                item = page.locator('#allocation-stage [data-canvas-item="machine:fixture"]')
                item.focus()
                page.keyboard.press('Enter')
                expect(item).to_be_focused()
                x = item.bounding_box()['x']
                page.keyboard.press('ArrowRight')
                assert abs(item.bounding_box()['x'] - x - 20) < 1
                expect(page.locator('#allocation-save')).to_be_disabled()
                page.evaluate('() => { window.__allocNodeBefore = document.querySelector("#allocation-stage [data-canvas-item=\\"machine:fixture\\"]"); window.__allocDialogClosed = false; }')
                page.keyboard.press('m')
                expect(page.locator('#allocation-edit-dialog')).to_be_visible()
                expect(page.locator('#allocation-edit-dialog')).to_have_attribute('aria-labelledby','allocation-edit-dialog-title')
                expect(page.locator('#allocation-edit-dialog-title')).to_be_visible()
                page.evaluate('() => document.getElementById("allocation-edit-dialog").addEventListener("close", () => { window.__allocDialogClosed = true; }, {once:true})')
                page.keyboard.press('Escape')
                page.wait_for_function('window.__allocDialogClosed')
                expect(page.locator('#allocation-edit-dialog')).to_be_hidden()
                expect(item).to_be_focused()
                assert page.evaluate('() => { const cur = document.querySelector("#allocation-stage [data-canvas-item=\\"machine:fixture\\"]"); return cur === window.__allocNodeBefore && document.activeElement === cur; }')
                page.keyboard.press('Escape')
                expect(item).to_have_attribute('aria-pressed','false')
                expect(item).to_be_visible()
                stage = page.locator('#allocation-stage').bounding_box()
                loc = item.bounding_box()
                x,y = loc['x']+loc['width']/2,loc['y']+loc['height']/2
                page.mouse.move(x,y)
                page.mouse.down()
                page.mouse.move(stage['x']+441,stage['y']+86,steps=12)
                page.mouse.up()
                expect(page.locator('#allocation-popover')).to_be_visible()
                expect(page.locator('#allocation-popover input[type=checkbox]')).to_have_count(2)
                page.locator('#allocation-undo-move').click()
                expect(page.locator('#allocation-popover')).to_be_hidden()
                expect(page.locator('#allocation-save')).to_be_disabled()

                page.locator('#allocation-pool-tasks').click()
                token = page.locator('[data-canvas-item="task:'+note['id']+'"]')
                expect(token).to_be_visible()
                token.focus()
                page.keyboard.press('Space')
                expect(token).to_be_focused()
                expect(page.locator('#allocation-quick-form')).to_be_visible()
                page.keyboard.press('Escape')
                dest = page.locator('#allocation-stage [data-machine-target=fixture]')
                token.drag_to(page.locator('#allocation-viewport'), target_position={'x':14,'y':410})
                expect(page.locator('#allocation-status')).to_contain_text('只能拖入')
                expect(page.locator('#allocation-save')).to_be_disabled()
                token.drag_to(dest, target_position={'x':100,'y':25})
                expect(dest.locator('.alloc-tag.task_ids')).to_contain_text('Fixture Note')
                expect(page.locator('#allocation-save')).to_be_enabled()
                page.keyboard.press('Control+z')
                expect(page.locator('#allocation-save')).to_be_disabled()
                page.keyboard.press('Control+Shift+z')
                expect(page.locator('#allocation-save')).to_be_enabled()
                with page.expect_response(lambda response: '/api/allocations/batch' in response.url) as saved:
                    page.locator('#allocation-save').click()
                assert saved.value.status == 200
                result = {row['id']:row for row in client.get('/api/snapshot').json()['machines']}['fixture']
                assert [row['id'] for row in result['assigned_users']] == [p1] and result['task_ids'] == [note['id']]
                assert result['task_labels'] == ['Fixture Note']
                tags = {kind: dest.locator(f'.alloc-tag.{kind}')
                        for kind in ('person_ids','task_ids')}
                names = {'person_ids':'Person One', 'task_ids':'Fixture Note'}
                measurements = {}
                for width in (1440,1024):
                    page.set_viewport_size({'width':width,'height':1050})
                    measurements[width] = {kind: tag_geometry(tag, names[kind]) for kind, tag in tags.items()}
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                print(f'Canvas tag text geometry (CSS px): {measurements}', flush=True)
                for checks in measurements.values():
                    for geometry in checks.values():
                        assert_centered(geometry)

                page.emulate_media(forced_colors='active', contrast='more', reduced_motion='reduce')
                for kind, tag in tags.items():
                    expect(tag).to_have_css('border-top-style','solid')
                    assert_centered(tag_geometry(tag, names[kind]))
                page.emulate_media(forced_colors='none', contrast='no-preference', reduced_motion='no-preference')
                # Render a long mixed-script name via the same chip formatter at 200% text scale.
                long_text = '长标签' * 9 + ' UnbrokenLabel' * 3
                page.evaluate("document.documentElement.style.fontSize = '32px'")
                for kind, tag in tags.items():
                    label = tag.locator('.alloc-tag-name')
                    label.evaluate('(label, text) => { label.innerHTML = chipName(text); }', long_text)
                    geometry = tag_geometry(tag, long_text)
                    assert len(geometry['xOffsets']) > 1, geometry
                    assert_centered(geometry)
                    label.evaluate('(label, text) => { label.innerHTML = chipName(text); }', names[kind])
                page.evaluate("document.documentElement.style.fontSize = ''")
                page.set_viewport_size({'width':1440,'height':1050})
                dest.screenshot(path=OUT/'an382-canvas-tags.png')
                for kind, tag in tags.items():
                    detach = tag.locator('.alloc-detach')
                    if kind == 'person_ids':
                        detach.press('Enter')
                    else:
                        detach.click()
                    expect(tag).to_have_count(0)
                    page.keyboard.press('Control+z')
                    expect(tag).to_be_visible()
                expect(page.locator('#allocation-save')).to_be_disabled()
                assert [row['person_id'] for row in client.get('/api/schedule/machines').json()['machines'][0]['spans']] == [p1]

                for locale in ('en','zh-CN'):
                    page.locator('#locale-select').select_option(locale)
                    for width in (1440,1024,960,730,390,320):
                        page.set_viewport_size({'width':width,'height':850})
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (locale,width)
                    expect(page.locator('#allocation-mobile')).to_be_visible()
                for width in (390,320):
                    page.set_viewport_size({'width':width,'height':850})
                    expect(page.locator('#allocation-mobile')).to_be_visible()
                    assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
                    assert len(page.locator('#rail-links button').all()) == 6
                    assert all(button.bounding_box()['height'] >= 44 and button.bounding_box()['width'] >= 44
                               for button in page.locator('#rail-links button').all())
                    for selector in ('#allocation-refresh', '#allocation-dock .allocation-actions .control:visible', '.alloc-pool-items .control:visible', '.allocation-pool-switch button:visible'):
                        boxes = [el.bounding_box() for el in page.locator(selector).all()]
                        assert boxes and all(box['height'] >= 44 and box['width'] >= 44 for box in boxes), (width, selector, boxes)
                    narrow = page.locator('#allocation-mobile [data-allocation-edit=fixture]')
                    assert narrow.bounding_box()['height'] >= 44
                    expect(page.locator('#allocation-draft')).to_have_css('position','static')
                narrow.click()
                editor = page.locator('#allocation-edit-dialog')
                editor.locator(f'[name=person_ids][value="{p2}"]').check()
                editor.locator('[type=submit]').click()
                expect(editor).to_be_hidden()
                expect(narrow).to_be_focused()
                client.put('/api/machines/fixture/assignees',json={'person_ids':[]}).raise_for_status()
                with page.expect_response(lambda response: '/api/allocations/batch' in response.url) as conflict:
                    page.locator('#allocation-save').click()
                assert conflict.value.status == 409
                expect(page.locator('#allocation-conflict-dialog')).to_be_visible()
                expect(page.locator('.allocation-diff')).to_contain_text('Person Two')
                page.locator('#allocation-drop-conflicts').click()
                expect(page.locator('#allocation-save')).to_be_disabled()
                assert not errors, errors
            finally:
                page.close()
            # Coarse-pointer 1440px touch-target verification (tag detach & dock buttons >= 44px)
            client.put('/api/machines/fixture/assignees',json={'person_ids':[p1]}).raise_for_status()
            touch_page, touch_errors = open_api_page(browser, client, has_touch=True)
            try:
                touch_page.set_viewport_size({'width':1440,'height':1050})
                touch_page.evaluate("(coords) => localStorage.setItem('wattline.allocate.layout.v1',JSON.stringify(coords))",coords)
                touch_page.reload()
                assert touch_page.evaluate("matchMedia('(pointer: coarse)').matches")
                touch_page.locator('[data-workspace-allocate]').click()
                touch_page.wait_for_function('allocation.tasks.length === 1')
                for zoom_outs in (0,1,3):  # 100%, 90%, 60%
                    for _ in range(zoom_outs):
                        touch_page.locator('#allocation-out').click()
                    for kind, name in names.items():
                        tag = touch_page.locator(f'#allocation-stage [data-machine-target=fixture] .alloc-tag.{kind}')
                        assert_centered(tag_geometry(tag, name), 44)
                touch_page.locator('#allocation-reset-zoom').click()
                for selector in ('#allocation-refresh', '#allocation-dock .allocation-actions .control:visible', '.alloc-pool-items .control:visible'):
                    boxes = [el.bounding_box() for el in touch_page.locator(selector).all()]
                    assert boxes and all(box['height'] >= 44 for box in boxes), (selector, boxes)
                assert not touch_errors, touch_errors
            finally:
                touch_page.close()
            # Delayed GET /api/tasks returning while machine editor is open must render on Escape cancel and restore focus.
            delayed_page, delayed_errors = open_api_page(browser, client)
            try:
                held_tasks = []
                delayed_page.route(ORIGIN + '/api/tasks', lambda route: held_tasks.append(route))
                delayed_page.locator('#rail-links [data-workspace-allocate]').click()
                delayed_page.locator('#allocation-pool-tasks').click()
                delayed_item = delayed_page.locator('#allocation-stage [data-canvas-item="machine:fixture"]')
                delayed_item.focus()
                delayed_page.keyboard.press('m')
                delayed_editor = delayed_page.locator('#allocation-edit-dialog')
                expect(delayed_editor).to_be_visible()
                assert len(held_tasks) == 1, held_tasks
                task_response = client.get('/api/tasks')
                held_tasks.pop().fulfill(body=task_response.content, status=task_response.status_code, content_type='application/json')
                delayed_page.wait_for_function('allocation.tasks.length === 1 && allocation.pendingPaint === true')
                delayed_task = delayed_page.locator(f'.alloc-pool-items [data-canvas-item="task:{note["id"]}"]')
                assert delayed_task.count() == 0
                delayed_page.keyboard.press('Escape')
                expect(delayed_editor).to_be_hidden()
                expect(delayed_task).to_have_count(1)
                expect(delayed_task).to_be_visible()
                expect(delayed_item).to_be_focused()
                assert not delayed_errors, delayed_errors
            finally:
                delayed_page.close()
            # Delayed GET /api/tasks returning between pointerdown and pointerup must not break card click selection.
            click_page, click_errors = open_api_page(browser, client)
            try:
                held_click_tasks = []
                click_page.route(ORIGIN + '/api/tasks', lambda route: held_click_tasks.append(route))
                click_page.locator('#rail-links [data-workspace-allocate]').click()
                click_page.locator('#allocation-pool-tasks').click()
                click_item = click_page.locator('#allocation-stage [data-canvas-item="machine:fixture"]')
                expect(click_item).to_have_attribute('aria-pressed', 'false')
                click_box = click_item.bounding_box()
                assert click_box is not None
                click_page.mouse.move(click_box['x'] + click_box['width'] / 2, click_box['y'] + click_box['height'] / 2)
                click_page.mouse.down()
                assert len(held_click_tasks) == 1, held_click_tasks
                task_response = client.get('/api/tasks')
                held_click_tasks.pop().fulfill(body=task_response.content, status=task_response.status_code, content_type='application/json')
                click_page.wait_for_function('allocation.tasks.length === 1 && allocation.pendingPaint === true')
                click_task = click_page.locator(f'.alloc-pool-items [data-canvas-item="task:{note["id"]}"]')
                assert click_task.count() == 0
                click_page.mouse.up()
                expect(click_task).to_have_count(1)
                expect(click_task).to_be_visible()
                expect(click_item).to_have_attribute('aria-pressed', 'true')
                assert click_page.evaluate('allocation.pendingPaint === false')
                assert not click_errors, click_errors
            finally:
                click_page.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as p:
        with p.chromium.launch(executable_path=args.browser) as browser:
            check_schedule(browser)
            check_canvas(browser)
            print('PASS: person and task text centered at 1440px and 1024px, wrapped, detachable and zoom-aware')
            print("PASS: canvas geometry, keyboard, real note drag, atomic persistence, conflict dialog, narrow editor and navigation")
            print('PASS: live API timetable, parallel lanes, independent anomaly, pre-tracking dates, narrow cards and existing detail charts')
