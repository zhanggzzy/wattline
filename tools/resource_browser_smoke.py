"""Run browser journeys against the in-process resource API and synthetic data."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from wattline.app import create_app
from wattline.config import Config, Machine
from wattline.machine_views import SourceObservation
from wattline.service import Monitor, metrics_from

ORIGIN = 'http://localhost'
OUT = Path(__file__).resolve().parents[1] / 'artifacts'


def open_api_page(browser, client, has_touch=False, snapshot_transform=None):
    def forward(route):
        request = route.request
        if not request.url.startswith(ORIGIN+'/'):
            return route.abort()
        headers = {name:value for name,value in request.headers.items() if name in ('content-type','sec-fetch-site')}
        response = client.request(request.method, request.url.removeprefix(ORIGIN),
                                  headers=headers, content=request.post_data_buffer)
        if snapshot_transform is not None and request.url == ORIGIN+'/api/snapshot':
            return route.fulfill(json=snapshot_transform(response.json()))
        route.fulfill(status=response.status_code, body=response.content,
                      content_type=response.headers.get('content-type'))

    page = browser.new_page(viewport={'width':1440,'height':1000}, has_touch=has_touch)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.route('**/*', forward)
    page.goto(ORIGIN)
    return page, errors


def check_overview_power(browser):
    with TemporaryDirectory() as directory:
        hosts = tuple(Machine(id=id, expected_host_id=identity*32, mode='ssh', ssh_alias=id)
                      for id,identity in (('synthetic-host','a'),('synthetic-container','b')))
        config = Config(data_dir=Path(directory), machines=hosts)
        now = int(time.time()*1000)
        monitor = Monitor(config, clock=lambda:now)
        monitor.start_sampler = lambda _machine: None

        def synthetic(scope, at, gpus):
            return {'status':'normal','observed_at':at,'received_at':at,
                    'metrics':metrics_from({'scope':scope,'gpus':gpus}, None)}

        monitor.latest.update({
            'synthetic-host':synthetic('host',now-200,[
                {'uuid':'GPU-shared','power_w':120,'power_limit_w':225,'default_power_limit_w':450},
                {'uuid':'GPU-measured','power_w':50,'power_limit_w':200},
                {'uuid':'GPU-idle','power_w':0},
            ]),
            'synthetic-container':synthetic('container',now-100,[
                {'uuid':'GPU-shared','power_w':150},
                {'uuid':'GPU-rating-only','default_power_limit_w':350},
            ]),
        })
        with TestClient(create_app(config, monitor=monitor), base_url=ORIGIN) as client:
            page, errors = open_api_page(browser, client)
            cards = page.locator('.overview-metrics > .metric')
            power = cards.last
            expect(cards).to_have_count(3)
            expect(power).to_contain_text('当前总功率')
            expect(power).to_contain_text('额定口径为 GPU 默认功率上限')
            expect(power.locator('[data-value=watts]')).to_have_text('200')
            expect(power.locator('[data-value=rated-watts]')).to_have_text('800')
            expect(power.locator('[data-value=power-count]')).to_have_text('3/4 张可见 GPU 有读数')
            expect(power.locator('[data-value=rated-power-count]')).to_have_text('2/4 张可见 GPU 有读数')

            for locale in ('zh-CN','en'):
                page.locator('#locale-select').select_option(locale)
                expect(power).to_contain_text('总额定功率' if locale == 'zh-CN' else 'Total rated power')
                for width in (1440, 976, 975, 730, 390, 320):
                    page.set_viewport_size({'width':width,'height':900})
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (locale,width)
                    bounds = cards.evaluate_all("""cards => cards.map(card => ({
                      top:card.getBoundingClientRect().top, width:card.clientWidth, scrollWidth:card.scrollWidth
                    }))""")
                    if width > 975:
                        assert len({card['top'] for card in bounds}) == 1, bounds
                    else:
                        assert bounds[0]['top'] == bounds[1]['top'] < bounds[2]['top'], bounds
                    assert all(card['scrollWidth'] <= card['width'] for card in bounds), (locale,width,bounds)

            page.locator('.overview-metrics').screenshot(path=OUT/'an164-power-320.png')
            page.set_viewport_size({'width':1440,'height':900})
            page.locator('#locale-select').select_option('zh-CN')
            page.locator('.overview-metrics').screenshot(path=OUT/'an164-power-desktop.png')
            for snapshot in monitor.latest.values():
                for gpu in snapshot['metrics']['gpus']:
                    gpu.pop('default_power_limit_w', None)
            page.reload()
            expect(power.locator('[data-value=rated-watts]')).to_have_text('—')
            expect(power.locator('[data-value=rated-power-count]')).to_have_text('0/4 张可见 GPU 有读数')
            expect(power.locator('[data-value=watts]')).to_have_text('200')
            assert not errors, errors
            page.close()


def check_machine_sources(browser):
    with TemporaryDirectory() as directory:
        ids = ('fixture-host','fixture-container-one','fixture-container-two','fixture-other')
        hosts = tuple(Machine(id=id, expected_host_id=key*32, mode='ssh', ssh_alias=id)
                      for id,key in zip(ids,'abcd'))
        config = Config(data_dir=Path(directory), machines=hosts)
        now = int(time.time()*1000)
        monitor = Monitor(config, clock=lambda:now)
        monitor.start_sampler = lambda _source: None
        monitor.history.prepare()
        for index, source in enumerate(hosts):
            container = index in (1,2)
            scope = 'container' if container else 'host'
            boot = ('11111111-1111-4111-8111-111111111111' if index < 3
                    else '22222222-2222-4222-8222-222222222222')
            at = now-1000+index
            metrics = metrics_from({
                'scope':scope, 'cpu_count':2 if container else 8,
                'memory':{'used_bytes':1024**3, 'total_bytes':(2 if container else 8)*1024**3} if index else None,
                'gpu_inventory_complete':True,
                'gpus':[{'uuid':'GPU-fixture-one','power_w':100,'power_kind':'reported'}] if index < 3 else [],
            }, 60 if container else 0 if index == 0 else 25)
            observation = SourceObservation.from_sample(boot, scope, 'ab'*32 if index == 1 else None, at)
            sample = {'source':'ssh','observed_at':at,'received_at':at,'status':'normal','boot':boot,
                      'metrics':metrics,'source_observation':observation}
            monitor.history.append(source.history_key,'synthetic',sample)
            monitor.latest[source.id] = sample

        with TestClient(create_app(config, monitor=monitor), base_url=ORIGIN) as client:
            room = client.post('/api/rooms',json={'name':'Fixture room'}).json()['id']
            for source in hosts[:3]:
                client.put(f'/api/resources/{source.id}/room',json={'room_id':room}).raise_for_status()
            client.post('/api/clusters',json={'name':'Fixture cluster','members':list(ids[:3])}).raise_for_status()
            page, errors = open_api_page(browser, client)
            expect(page.locator('[data-value=online]')).to_have_text('2 / 2')
            expect(page.locator('[data-value=watts]')).to_have_text('100')
            for locale, memory_label in [('en','Memory'), ('zh-CN','内存')]:
                page.locator('#locale-select').select_option(locale)
                for kind in ('room','cluster'):
                    page.locator(f'#overview-tab-{kind}').click()
                    table = page.locator('.group-summary')
                    expect(table.get_by_role('columnheader',name='CPU',exact=True)).to_be_visible()
                    expect(table.get_by_role('columnheader',name=memory_label,exact=True)).to_be_visible()
                    expect(table.locator('[data-group-reading=cpu]')).to_have_text('0% · 1/1')
                    expect(table.locator('[data-group-reading=memory]')).to_contain_text('1.0 GiB / 2.0 GiB')
                    page.locator('[data-overview-metric=memory]').click()
                    page.wait_for_function('state.history?.keys[0] === "memory" && state.history.points.at(-1).values[0] === 50')
                    expect(page.locator('#chart-legend [data-legend-group]')).to_have_text(f'Fixture {kind}')
                    table.get_by_role('button',name=f'Fixture {kind}',exact=True).click()
                    expect(page.locator('.metric:has([data-group-reading=cpu]) .metric-name')).to_have_text('CPU')
                    expect(page.locator('.metric:has([data-group-reading=memory]) .metric-name')).to_have_text(memory_label)
                    expect(page.locator('.metric [data-group-reading=memory]')).to_contain_text('50%')
                    page.locator('#breadcrumb [data-overview]').click()
            page.locator('#overview-tab-machine').click()
            expect(page.locator('#host-rows [data-machine-row]')).to_have_count(2)
            page.locator('#host-search').fill('fixture-container-one')
            expect(page.locator('#host-rows [data-machine-row]')).to_have_attribute('data-machine-row',ids[0])
            page.locator('#host-rows .row-open').click()
            expect(page.locator('#page-heading')).to_have_text(ids[0])
            expect(page.locator('[data-value=card-cpu]')).to_have_text('0%')
            expect(page.locator('[data-value=card-memory]')).to_have_text('50%')
            page.wait_for_function('state.history?.points.at(-1)?.values[0] === 0 && !state.history.scope')
            page.locator('.machine-sources summary').click()
            expect(page.locator('.machine-sources')).to_contain_text('abababababab')
            expect(page.locator('.machine-sources')).to_contain_text(ids[2])
            page.locator(f'[data-configure-source="{ids[1]}"]').click()
            expect(page.locator('#machine-target')).to_have_text(ids[1])
            page.locator('#machine-cancel').click()
            page.locator('#trend-source').select_option(ids[1])
            page.wait_for_function('state.history?.scope === "container" && state.history.points.at(-1).values[0] === 60')

            monitor.latest[ids[0]] = {'observed_at':now,'received_at':now,'status':'offline','metrics':None}
            page.wait_for_function('getHost()?.scope === "container"')
            expect(page.locator('.scope-note')).to_contain_text('容器')
            expect(page.locator('[data-value=card-cpu]')).to_have_text('60%')
            page.goto(ORIGIN+'/#device/'+ids[1])
            expect(page.locator('#page-heading')).to_have_text(ids[0])
            check_sidebar_order(page, client, ids, room)
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            for source in ids[1:3]:
                metrics = monitor.latest[source]['metrics']
                metrics['memory'].update(used_bytes=2643*1024**3//10,total_bytes=10075*1024**3//10)
                metrics['memory_percent'] = 100*metrics['memory']['used_bytes']/metrics['memory']['total_bytes']
            page.goto(ORIGIN+'/#room/'+room)
            expect(page.locator('.room-detail-metrics [data-group-reading=memory]')).to_contain_text('264.3 GiB / 1007.5 GiB')
            for width in (1440,320):
                page.set_viewport_size({'width':width,'height':900})
                section = page.locator('.room-detail-metrics')
                assert section.evaluate('el => [...el.children].every(card => card.scrollWidth <= card.clientWidth)')
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                section.screenshot(path=OUT/f'an379-room-capacity-{width}.png')
            assert not errors, errors
            page.close()


def check_sidebar_order(page, client, ids, room):
    rail = page.locator('#rail-nav')
    mode = rail.locator('#rail-order')
    entries = rail.locator('.rail-machine')
    requests = []
    page.on('request', lambda request: requests.append(request.post_data_json)
            if request.method == 'PUT' and request.url.endswith('/api/resources/order') else None)

    def saved_order():
        return client.get('/api/snapshot').json()['resource_order']

    def expect_order(ids):
        expect(entries).to_have_count(len(ids))
        page.wait_for_function(
            'ids => [...document.querySelectorAll("#rail-nav .rail-machine")].map(entry => entry.dataset.host).join() === ids.join()',
            arg=ids)

    expect(mode).to_have_value('manual')
    expect(mode).to_have_accessible_name('机器侧栏排序方式')
    expect(mode.locator('option')).to_have_text(['拖拽排序','按集群组织'])
    expect_order([ids[0],ids[3]])
    handle = rail.locator(f'[data-sort-host="{ids[0]}"]')
    source = handle.bounding_box()
    target = entries.last.bounding_box()
    page.mouse.move(source['x']+source['width']/2,source['y']+source['height']/2)
    page.mouse.down()
    page.mouse.move(target['x']+target['width']/2,target['y']+target['height']*0.75,steps=8)
    page.mouse.up()
    manual_order = [ids[3],ids[0]]
    expect_order(manual_order)
    assert saved_order() == manual_order
    assert requests == [{'resources':manual_order}]

    west_name = 'West <lab> & storage'
    west = client.post('/api/rooms',json={'name':west_name}).json()['id']
    client.put(f'/api/resources/{ids[1]}/room',json={'room_id':west}).raise_for_status()
    cluster_name = 'Secondary & fleet'
    cluster = client.post('/api/clusters',json={'name':cluster_name,'members':[ids[1]]}).json()['id']
    mode.focus()
    mode.select_option('cluster')
    expect(mode).to_be_focused()
    expect(rail.locator('[data-sort-host]')).to_have_count(0)
    first_cluster = rail.get_by_role('region',name='Fixture cluster')
    second_cluster = rail.get_by_role('region',name=cluster_name)
    unassigned = rail.get_by_role('region',name='未入集群')
    expect(unassigned.get_by_role('group',name='未设机房')).to_contain_text(ids[3])
    first = first_cluster.locator(f'[data-host="{ids[0]}"]')
    second = second_cluster.locator(f'[data-host="{ids[0]}"]')
    expect(first_cluster.get_by_role('group',name='Fixture room')).to_contain_text(ids[0])
    expect(second_cluster.get_by_role('group',name='Fixture room')).to_contain_text(ids[0])
    expect(rail.locator(f'[data-host="{ids[1]}"], [data-host="{ids[2]}"]')).to_have_count(0)
    expect(first).to_have_count(1)
    expect(second).to_have_count(1)
    second.press('Enter')
    expect(page.locator('#page-heading')).to_have_text(ids[0])
    expect(first).to_have_attribute('aria-current','page')
    expect(second).to_have_attribute('aria-current','page')
    second.focus()

    # The page's normal snapshot poll handles membership and room updates.
    client.put(f'/api/resources/{ids[3]}/room',json={'room_id':west}).raise_for_status()
    client.put(f'/api/clusters/{cluster}',json={'name':cluster_name,'members':[ids[1],ids[3]]}).raise_for_status()
    expect(second_cluster.get_by_role('group',name=west_name)).to_contain_text(ids[3])
    expect(rail.locator('lab')).to_have_count(0)
    expect(unassigned).to_have_count(0)
    expect(second).to_be_focused()
    assert requests == [{'resources':manual_order}]
    assert saved_order() == manual_order

    page.locator('#locale-select').select_option('en')
    expect(mode).to_have_accessible_name('Machine sidebar order')
    expect(mode.locator('option')).to_have_text(['Drag to reorder','Group by cluster'])
    page.locator('.rail').screenshot(path=OUT/'an236-sidebar-cluster-desktop.png')
    page.set_viewport_size({'width':320,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    expect(second_cluster).to_be_visible()
    page.locator('#rail-nav').screenshot(path=OUT/'an236-sidebar-cluster-mobile.png')
    page.locator('#rail-toggle').press('Space')
    expect(page.locator('#rail-toggle')).to_have_attribute('aria-expanded','false')
    page.reload()
    expect(mode).to_have_value('cluster')
    expect(second).to_have_accessible_name(f'{ids[0]} · Healthy · {cluster_name} · Fixture room')
    expect(second.locator('.status-dot.normal')).to_be_visible()
    expect(second.locator('.machine-icon')).to_be_visible()
    second.press('Space')
    expect(second).to_have_attribute('aria-current','page')
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.locator('.rail').screenshot(path=OUT/'an236-sidebar-cluster-compact.png')

    second.focus()
    client.put(f'/api/clusters/{cluster}',json={'name':cluster_name,'members':[ids[3]]}).raise_for_status()
    expect(second).to_have_count(0)
    expect(first).to_be_focused()

    mode.focus()
    mode.select_option('manual')
    expect(mode).to_have_value('manual')
    expect(mode).to_be_focused()
    expect_order(manual_order)
    assert requests == [{'resources':manual_order}]
    handle.press('ArrowUp')
    expect_order([ids[0],ids[3]])
    expect(handle).to_be_focused()
    assert saved_order() == [ids[0],ids[3]]
    assert requests == [{'resources':manual_order},{'resources':[ids[0],ids[3]]}]


def check_resources(browser):
    with TemporaryDirectory() as directory:
        hosts = tuple(Machine(id=id, expected_host_id=identity*32, mode='ssh',
                              ssh_alias=id, enabled=False, require_gpu=False)
                      for id,identity in (('east-cpu','a'),('west-cpu','b'),('unplaced-cpu','c')))
        config = Config(data_dir=Path(directory), machines=hosts)

        async def synthetic(resource_id, settings):
            return {'identity':'synthetic-pool','scope':'logical','observed_at':int(time.time()*1000),
                    'health':'degraded','capacity':{'used_bytes':3*1024**4,'total_bytes':8*1024**4},
                    'pools':[{'id':'p1','name':'Logical pool','used_bytes':3*1024**4,
                              'total_bytes':8*1024**4,'health':'degraded'}],
                    'members':[{'name':'Synthetic member','role':'data','health':'degraded'}]}

        monitor = Monitor(config, storage_adapters={'fixture':synthetic})
        with TestClient(create_app(config, monitor=monitor), base_url=ORIGIN) as client:
            page, errors = open_api_page(browser, client)
            expect(page.locator('.attention-panel')).to_be_visible()
            page.locator('[data-add-machine]').click()
            page.locator('[name=hardware_kind]').select_option('storage')
            page.locator('[name=storage_name]').fill('Synthetic NAS')
            page.locator('#registration-user [name=shared]').check()
            page.locator('#machine-save').click()
            expect(page.locator('#page-heading')).to_have_text('Synthetic NAS')
            expect(page.locator('.page-title .status')).to_have_text('待接入采集')
            expect(page.locator('.machine-assignees')).to_have_text('共享')
            expect(page.locator('.metric').first).to_contain_text('—')

            page.locator('[data-configure-machine]').click()
            page.locator('[name=storage_kind]').select_option('storage_cluster')
            page.locator('[name=adapter]').select_option('fixture')
            page.locator('#machine-save').click()
            expect(page.locator('.metric').first).to_contain_text('3.0 TiB / 8.0 TiB')
            expect(page.get_by_text('Logical pool', exact=True)).to_be_visible()
            expect(page.get_by_text('Synthetic member · data', exact=True)).to_be_visible()

            page.locator('#rail-nav [data-overview]').click()
            expect(page.locator('.page-title .eyebrow')).to_contain_text('机器总览')
            assert page.locator('#rail-links .nav-icon svg').count() == 6
            locale_color = page.locator('#locale-select').evaluate('el => getComputedStyle(el).color')
            assert locale_color != 'rgb(35, 75, 62)', locale_color
            from wattline.resources import update_alerts
            with monitor.history.connect() as db:
                update_alerts(db,'east-cpu','cpu','east-cpu',int(time.time()*1000),
                              {'collection':('warning','synthetic second alert')},{},None)
            page.locator('.attention-panel [data-event]').first.press('Enter')
            expect(page.locator('.page-title .eyebrow')).to_contain_text('告警中心')
            expect(page.locator('#alert-detail')).to_contain_text('Synthetic NAS')
            expect(page.locator('#alert-detail')).to_contain_text('Z')
            expect(page.locator('#alert-status')).to_have_css('border-top-left-radius','8px')
            expect(page.locator('#alert-rows tbody tr')).to_have_count(2)
            expect(page.locator('#alert-rows .alert-row-selected [aria-current="true"]')).to_have_count(1)
            page.emulate_media(forced_colors='active')
            page.evaluate('document.activeElement?.blur()')
            selected_btn = page.locator('#alert-rows .alert-row-selected [aria-current="true"]')
            selected_fc = selected_btn.evaluate(
                'el => { const cs = getComputedStyle(el); const td = getComputedStyle(el.closest("tr").querySelector("td")); return {focusVisible: el.matches(":focus-visible"), outline: cs.outlineStyle, outlineWidth: cs.outlineWidth, outlineOffset: cs.outlineOffset, border: cs.borderTopStyle, borderWidth: cs.borderTopWidth, rowStartWidth: td.borderLeftWidth, rowStartStyle: td.borderLeftStyle}; }')
            unselected_fc = page.locator('#alert-rows tbody tr:not(.alert-row-selected) .row-open').first.evaluate(
                'el => { const cs = getComputedStyle(el); const td = getComputedStyle(el.closest("tr").querySelector("td")); return {outline: cs.outlineStyle, border: cs.borderTopStyle, borderWidth: cs.borderTopWidth, rowStartWidth: td.borderLeftWidth}; }')
            assert not selected_fc['focusVisible'] and selected_fc['outline'] == 'none' and selected_fc['border'] == 'solid' and selected_fc['borderWidth'] == '2px' and selected_fc['rowStartStyle'] == 'solid' and selected_fc['rowStartWidth'] == '4px', selected_fc
            assert unselected_fc['outline'] == 'none' and unselected_fc['borderWidth'] == '0px' and unselected_fc['rowStartWidth'] != '4px', unselected_fc
            page.locator('#alert-search').focus()
            for _ in range(6):
                page.keyboard.press('Tab')
                if selected_btn.evaluate('el => el === document.activeElement'):
                    break
            expect(selected_btn).to_be_focused()
            focused_fc = selected_btn.evaluate(
                'el => { const cs = getComputedStyle(el); return {focusVisible: el.matches(":focus-visible"), outline: cs.outlineStyle, outlineWidth: cs.outlineWidth, outlineOffset: cs.outlineOffset, border: cs.borderTopStyle, borderWidth: cs.borderTopWidth}; }')
            assert focused_fc['focusVisible'] and focused_fc['border'] == 'solid' and focused_fc['borderWidth'] == '2px' and focused_fc['outline'] == 'solid' and focused_fc['outlineWidth'] == '3px' and focused_fc['outlineOffset'] == '3px', focused_fc
            page.emulate_media(forced_colors='none')
            page.locator('#alert-detail [data-host]').click()
            expect(page.locator('#page-heading')).to_contain_text('Synthetic NAS')
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert not errors, errors
            page.set_viewport_size({'width':1440,'height':1000})
            check_groups(page,client)
            assert not errors, errors
            page.close()


def check_machine_detail_cards(browser):
    gpu = Machine(id='mixed-gpu', name='Synthetic GPU Alias', mode='ssh', ssh_alias='gpu.invalid',
                  address='192.0.2.1', expected_host_id='a'*32, hardware_kind='gpu', expected_gpu_count=2)
    cpu = Machine(id='plain-cpu', name='Synthetic CPU Alias', mode='ssh', ssh_alias='cpu.invalid',
                  ssh_user='hide-test-account', expected_host_id='b'*32, hardware_kind='cpu',
                  machine_description='Registered chassis')
    with TemporaryDirectory() as directory:
        now = int(time.time()*1000)
        config = Config(data_dir=Path(directory), machines=(gpu,cpu))
        monitor = Monitor(config,clock=lambda:now)
        monitor.start_sampler = lambda _machine: None
        for machine in (gpu,cpu):
            is_gpu = machine is gpu
            metrics = metrics_from({
                'scope':'host','cpu_count':64 if is_gpu else 16,
                'memory':{'used_bytes':400*1024**3, 'total_bytes':1024**4},
                'root_disk':{'available_bytes':256*1024**3, 'total_bytes':512*1024**3},
                'system_identity':{'hostname':machine.id+'.fixture','cpu_architecture':'aarch64',
                                   **({'model':'Observed chassis'} if is_gpu else {})},
                'gpu_inventory_complete':is_gpu,
                'gpus':[{'uuid':'GPU-fixture-a','name':'Synthetic A100','memory_total_mib':40960,
                         'utilization_percent':25,'processes':[]},
                        {'uuid':'GPU-fixture-b','name':'Synthetic H100','memory_total_mib':81920,
                         'utilization_percent':75,'processes':[]}] if is_gpu else [],
                'driver_version':'synthetic-driver' if is_gpu else None,
            }, 45)
            monitor.set_inventory(machine,metrics['gpus'],complete=is_gpu)
            monitor.latest[machine.id] = {'status':'normal','observed_at':now,'received_at':now,'metrics':metrics}

        with TestClient(create_app(config,monitor=monitor),base_url=ORIGIN) as client:
            operator = client.post('/api/people',json={'name':'Case <literal>'}).json()
            client.put('/api/machines/mixed-gpu/assignees',json={'person_ids':[operator['id']]}).raise_for_status()
            task = client.post('/api/tasks',json={'title':'Verify throughput'}).json()
            revision = client.get('/api/snapshot').json()['machines'][0]['resource_revision']
            client.post('/api/allocations/batch', json={'edits':[{'id':'mixed-gpu',
                        'expected_resource_revision':revision,'task_ids':[task['id']]}]}).raise_for_status()

            def include_legacy_feed(snapshot):
                snapshot['machines'][0]['ssh_evidence'] = {'state':'observed','events':[
                    {'kind':'login','account':'synthetic-ssh-account','at':now}]}
                return snapshot

            page, errors = open_api_page(browser,client,snapshot_transform=include_legacy_feed)
            try:
                version = client.get('/api/snapshot').json()['product_version']
                expect(page.locator('#product-version')).to_have_text(f'Wattline v{version}')
                page.locator('#rail-machines [data-host=mixed-gpu]').click()
                expect(page.locator('#page-heading')).to_have_text('mixed-gpu.fixture')
                expect(page.locator('.machine-identity-line')).to_contain_text('192.0.2.1')
                expect(page.locator('.machine-identity-line')).to_contain_text('Observed chassis')
                expect(page.locator('.machine-metadata')).to_have_count(2)
                expect(page.locator('.machine-assignees .person-chip')).to_have_text('Case <literal>')
                expect(page.locator('.machine-metadata .person-chip').get_by_text('Verify throughput')).to_be_visible()
                expect(page.locator('#ssh-evidence')).to_have_count(0)
                expect(page.locator('#content')).not_to_contain_text('synthetic-ssh-account')
                cards = page.locator('.machine-resource-cards')
                expect(cards.locator('.machine-reading')).to_have_count(4)
                expect(cards.locator('#machine-reading-cpu')).to_contain_text('aarch64')
                expect(cards.locator('#machine-reading-cpu')).to_contain_text('45%')
                expect(cards.locator('#machine-reading-gpu')).to_contain_text('Synthetic A100')
                expect(cards.locator('#machine-reading-gpu')).to_contain_text('Synthetic H100')
                expect(cards.locator('#machine-reading-gpu')).to_contain_text('120.0 GiB')
                expect(cards.locator('#machine-reading-gpu')).to_contain_text('synthetic-driver')
                expect(cards.locator('#machine-reading-storage')).to_contain_text('512.0 GiB')
                expect(page.locator('#network-reading')).to_contain_text('暂无')
                monitor.latest['mixed-gpu']['metrics']['network_throughput'] = {'sample_seconds':8.25,'interfaces':[
                    {'name':'eth0','rx_bytes_per_second':2*1024**2,'tx_bytes_per_second':0},
                    {'name':'eth1','rx_bytes_per_second':9,'tx_bytes_per_second':128*1024},
                ]}
                expect(page.locator('#network-reading')).to_contain_text('8.25')
                expect(page.locator('#network-reading')).to_contain_text('2.00 MiB/s')
                expect(page.locator('#network-reading')).to_contain_text('0.00 B/s')
                expect(page.locator('#network-reading')).to_contain_text('128.00 KiB/s')
                for locale in ('en','zh-CN'):
                    page.locator('#locale-select').select_option(locale)
                    for width in (1440,320):
                        page.set_viewport_size({'width':width,'height':980})
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (locale,width)
                        assert cards.evaluate('el => [...el.children].every(card => card.scrollWidth <= card.clientWidth)')
                        if locale == 'zh-CN':
                            page.screenshot(path=OUT/f'an379-machine-{width}.png', full_page=True)
                page.emulate_media(forced_colors='active', contrast='more', reduced_motion='reduce')
                expect(cards.locator('#machine-reading-gpu')).to_have_css('border-top-style','solid')
                page.evaluate("document.documentElement.style.fontSize = '200%'")
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                page.evaluate("document.documentElement.style.fontSize = ''")
                page.emulate_media(forced_colors='none', contrast='no-preference', reduced_motion='no-preference')
                page.set_viewport_size({'width':1440,'height':1000})
                monitor.inventory_complete['mixed-gpu'] = False
                monitor.inventory['mixed-gpu'][1]['memory_total_mib'] = None
                del monitor.latest['mixed-gpu']['metrics']['network_throughput']
                expect(cards.locator('#machine-reading-gpu')).to_contain_text('已观测设备')
                expect(cards.locator('#machine-reading-gpu')).not_to_contain_text('120.0 GiB')
                expect(page.locator('#network-reading')).not_to_contain_text('0.00 B/s')
                page.locator('#rail-machines [data-host=plain-cpu]').click()
                expect(page.locator('#page-heading')).to_have_text('plain-cpu.fixture')
                expect(page.locator('.machine-identity-line')).to_contain_text('Registered chassis')
                expect(page.locator('.machine-identity-line')).not_to_contain_text('hide-test-account')
                expect(cards.locator('.machine-reading')).to_have_count(3)
                expect(cards.locator('#machine-reading-cpu')).to_contain_text('16')
                expect(cards.locator('#machine-reading-cpu')).to_contain_text('aarch64')
                assert not errors, errors
            finally:
                page.close()


def check_primary_people(page, client):
    page.locator('#rail-links [data-workspace-manage]').click()
    expect(page.locator('#manage-tab-people')).to_have_count(0)
    people_entry = page.locator('#rail-links [data-workspace-people]')
    people_entry.click()
    expect(people_entry).to_have_attribute('aria-current','page')
    assert page.url.endswith('#people')
    expect(page.locator('#page-heading')).to_have_text('人员名单')
    page.evaluate('window.__directoryWithoutReload = true')
    editor = page.locator('#people-dialog')
    name = editor.locator('textarea')
    listing = page.locator('#people-page')

    page.locator('#configure-people').click()
    name.fill('Synthetic new person')
    with page.expect_response(lambda res: res.url.endswith('/api/people') and res.request.method == 'POST') as created:
        page.locator('#people-save').click()
    assert created.value.status == 201
    expect(editor.get_by_text('Synthetic new person', exact=True)).to_be_visible()
    expect(listing.get_by_text('Synthetic new person', exact=True)).to_have_count(0)
    page.locator('#people-close').click()
    expect(editor).to_be_hidden()
    expect(listing.get_by_text('Synthetic new person',exact=True)).to_be_visible()
    assert page.evaluate('window.__directoryWithoutReload') is True
    expect(page.locator('#configure-people')).to_be_focused()

    current = client.get('/api/snapshot').json()['people']
    page.locator('#configure-people').click()
    page.locator('#people-close').click()
    expect(editor).to_be_hidden()
    page.locator('#configure-people').click()
    editor.get_by_role('button',name='为 Synthetic new person 改名').click()
    name.fill('Unsaved name')
    page.locator('#people-cancel-edit').click()
    page.locator('#people-close').click()
    expect(editor).to_be_hidden()
    page.locator('#configure-people').click()
    name.fill('Another unsaved name')
    page.keyboard.press('Escape')
    expect(editor).to_be_hidden()
    assert client.get('/api/snapshot').json()['people'] == current
    expect(listing.get_by_text('Synthetic new person',exact=True)).to_be_visible()
    expect(listing.get_by_text('Unsaved name',exact=True)).to_have_count(0)

    assert page.evaluate('window.__directoryWithoutReload') is True
    page.reload()
    expect(listing.get_by_text('Synthetic new person',exact=True)).to_be_visible()
    for locale in ('en','zh-CN'):
        page.locator('#locale-select').select_option(locale)
        for width in (320,1440):
            page.set_viewport_size({'width':width,'height':950})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width,locale)
    listing.screenshot(path=OUT/'an379-people-after-close.png')


def check_groups(page, client):
    check_primary_people(page, client)
    owner = client.post('/api/people',json={'name':'Synthetic owner'}).json()['id']
    page.locator('#rail-nav [data-workspace-manage]').click()
    expect(page.locator('.page-title .eyebrow')).to_contain_text('资源管理')
    expect(page.locator('#manage-tab-room')).to_have_attribute('aria-selected','true')

    def add_room(name, person=''):
        page.locator('#manage-tab-panel [data-edit-group=room]:not([data-edit-id])').click()
        page.locator('#group-form [name=group_name]').fill(name)
        if person:
            page.locator('#group-form [name=person]').select_option(person)
        page.locator('#group-save').click()
        expect(page.locator('#manage-tab-panel').get_by_text(name,exact=True)).to_be_visible()

    # Allow the next poll to pick up the test directory entry before opening the editor.
    page.wait_for_function('state.snapshot.people.some(person => person.name === "Synthetic owner")')
    add_room('East Room',str(owner))
    add_room('West Room')

    snapshot = client.get('/api/snapshot').json()
    rooms = {room['name']:room['id'] for room in snapshot['groups']['rooms']}
    storage = snapshot['storage'][0]['id']
    for resource,room in ((storage,'East Room'),('east-cpu','East Room'),('west-cpu','West Room')):
        client.put(f'/api/resources/{resource}/room',json={'room_id':rooms[room]}).raise_for_status()
    page.wait_for_function('state.snapshot.groups.rooms[0].members.length === 2')
    page.locator('#manage-tab-room').press('ArrowRight')
    expect(page.locator('#manage-tab-cluster')).to_be_focused()
    page.locator('#manage-tab-panel [data-edit-group=cluster]').click()
    page.locator('#group-form [name=group_name]').fill('Across Rooms')
    page.locator('#group-form [name=person]').select_option('shared')
    page.locator('#group-form [name=member_search]').fill('Synthetic NAS')
    page.locator(f'#group-member-options [value="{storage}"]').check()
    page.locator('#group-form [name=member_search]').fill('')
    page.locator('#group-member-options [value=west-cpu]').check()
    page.locator('#group-member-options [value=unplaced-cpu]').check()
    page.locator('#group-save').click()
    expect(page.locator('#manage-tab-panel').get_by_text('Across Rooms',exact=True)).to_be_visible()
    page.locator('#rail-nav [data-overview]').click()
    expect(page.locator('#overview-tab-room')).to_have_attribute('aria-selected','true')
    expect(page.locator('.overview-metrics .metric')).to_have_count(3)
    expect(page.locator('.overview-metrics')).not_to_contain_text('存储')
    expect(page.locator('.group-summary')).to_contain_text('3.0 TiB / 8.0 TiB')
    assert page.locator('.overview-metrics').bounding_box()['y'] < page.locator('.attention-panel').bounding_box()['y']
    assert page.locator('.attention-panel').bounding_box()['y'] < page.locator('#overview-tab-room').bounding_box()['y']
    expect(page.locator('.attention-panel')).to_be_visible()
    expect(page.locator('.chart-panel')).to_be_visible()
    page.locator('#group-search').fill('East')
    expect(page.locator('.group-summary .resource-table tbody tr')).to_have_count(1)
    overview_size = page.locator('.overview-metrics .metric strong').first.evaluate(
        'el => parseFloat(getComputedStyle(el).fontSize)')
    page.locator('.group-summary').get_by_role('button',name='East Room').click()
    expect(page.locator('#page-heading')).to_have_text('East Room')
    tiles = page.locator('.room-detail-metrics')
    expect(tiles.locator('.metric')).to_have_count(4)
    for locale in ('en','zh-CN'):
        page.locator('#locale-select').select_option(locale)
        for width in (1440,320):
            page.set_viewport_size({'width':width,'height':950})
            assert tiles.locator('strong').first.evaluate('el => parseFloat(getComputedStyle(el).fontSize)') < overview_size
            assert tiles.evaluate('el => [...el.children].every(card => card.scrollWidth <= card.clientWidth)')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width,locale)
            if locale == 'zh-CN':
                tiles.screenshot(path=OUT/f'an379-room-{width}.png')
    page.set_viewport_size({'width':1440,'height':1000})
    expect(page.locator('#host-rows')).to_contain_text('east-cpu')
    expect(page.locator('#host-rows')).to_contain_text('未入集群')
    page.locator('.resource-panel').get_by_role('button',name='Across Rooms').click()
    expect(page.locator('#page-heading')).to_have_text('Across Rooms')
    expect(page.locator('#breadcrumb')).to_contain_text('East Room')
    expect(page.locator('.resource-panel').get_by_role('button',name='West Room')).to_be_visible()
    expect(page.locator('.resource-panel')).to_contain_text('未设机房')
    expect(page.locator('#host-rows [data-machine-row]')).to_have_count(3)
    page.locator('[data-overview-metric=storage]').click()
    page.wait_for_function('state.history?.series?.length === 1 && state.history.keys[0] === "storage"')
    page.locator('#trend-chart').press('ArrowLeft')
    expect(page.locator('#chart-announcement')).to_contain_text('有效')
    page.locator('#chart-data > summary').click()
    expect(page.locator('#chart-data table')).to_contain_text('Across Rooms')
    page.locator('#focus-trends').click()
    page.locator('[data-metric=cpu]').click()
    expect(page.locator('.trend-stack .plot canvas')).to_have_count(2)
    page.locator('#exit-trends').click()
    expect(page.locator('#focus-trends')).to_be_focused()

    page.locator('#rail-nav [data-overview]').click()
    expect(page.locator('#group-search')).to_have_value('East')
    page.locator('#overview-tab-room').press('End')
    expect(page.locator('#overview-tab-machine')).to_be_focused()
    expect(page.locator('.chart-panel')).to_have_count(0)
    page.locator('#device-kind').select_option('storage')
    expect(page.locator('#host-rows [data-machine-row]')).to_have_count(1)
    page.locator('#device-kind').select_option('')
    handle = page.locator(f'#host-rows [data-sort-host="{storage}"]')
    handle.press('ArrowUp')
    expect(handle).to_be_focused()
    expect(page.locator('#host-rows [data-machine-row]').nth(2)).to_have_attribute('data-machine-row',storage)
    assert client.get('/api/snapshot').json()['resource_order'][-2] == storage
    page.locator('#overview-tab-machine').press('ArrowLeft')
    expect(page.locator('#overview-tab-cluster')).to_be_focused()
    page.evaluate('window.scrollTo(0,0)')
    page.screenshot(path=OUT/'an164-cluster-desktop.png',full_page=True)
    for width in (390,320):
        page.set_viewport_size({'width':width,'height':840})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
    page.screenshot(path=OUT/'an164-cluster-320.png',full_page=True)


def check_layered_configuration(browser):
    field = 'idle_memory_tolerance_mib'
    hosts = tuple(Machine(id=id, expected_host_id=identity*32, mode='ssh', ssh_alias=id,
                          enabled=False, hardware_kind='gpu') for id,identity in (('east-gpu','a'),('west-gpu','b')))
    with TemporaryDirectory() as directory:
        config = Config(data_dir=Path(directory), machines=hosts)
        with TestClient(create_app(config), base_url=ORIGIN) as client:
            def seed(path, **body):
                return client.post(path, json=body).raise_for_status().json()['id']

            east = seed('/api/rooms', name='East Room', **{field:128})
            west = seed('/api/rooms', name='West Room')
            for machine,room in zip(hosts,(east,west)):
                client.put(f'/api/resources/{machine.id}/room',json={'room_id':room}).raise_for_status()
            across = seed('/api/clusters', name='Across Rooms', members=[host.id for host in hosts])
            local = seed('/api/clusters', name='East Workloads', members=['east-gpu'])
            page, errors = open_api_page(browser, client)
            page.set_viewport_size({'width':390,'height':844})
            deletes = []
            page.on('request', lambda request: deletes.append(request) if request.method == 'DELETE' else None)
            field_selector = f'[name={field}]'
            group_dialog = page.locator('#group-dialog')
            group_entry = page.locator('.page-title [data-edit-group]')
            global_dialog = page.locator('#global-configuration-dialog')
            machine_dialog = page.locator('#machine-dialog')

            page.get_by_role('button',name='全局配置').click()
            expect(global_dialog.locator(field_selector)).to_have_value('')
            expect(global_dialog.locator('#global-configuration-summary')).to_contain_text('256 MiB')
            expect(global_dialog.locator('[name=ssh_poll_reuse]')).to_have_value('')
            expect(global_dialog.locator('#ssh-poll-reuse-summary')).to_have_text('生效值 开启（来源：内置默认值）')
            global_dialog.locator(field_selector).fill('384')
            page.locator('#global-configuration-save').click()
            expect(global_dialog).to_be_hidden()

            page.locator('.group-summary').get_by_role('button',name='West Room',exact=True).click()
            group_entry.click()
            expect(group_dialog.locator('#group-configuration-summary')).to_contain_text('全局')
            expect(group_dialog.locator('#group-configuration-summary')).to_contain_text('384 MiB')
            expect(group_dialog.locator('[name=person]')).to_be_visible()
            page.locator('#group-cancel').click()
            page.locator('.resource-panel').get_by_role('button',name='Across Rooms').click()
            group_entry.click()
            expect(group_dialog.locator('#group-configuration-summary')).to_contain_text('按成员机器')
            rows = group_dialog.locator('#group-member-values li')
            expect(rows.filter(has_text='east-gpu')).to_contain_text('128 MiB')
            expect(rows.filter(has_text='east-gpu')).to_contain_text('East Room')
            expect(rows.filter(has_text='west-gpu')).to_contain_text('384 MiB')
            assert group_dialog.evaluate('dialog => dialog.scrollWidth <= dialog.clientWidth')
            group_dialog.screenshot(path=OUT/'an219-cross-room-zh.png')
            group_dialog.locator(field_selector).fill('512')
            page.locator('#group-save').click()
            expect(group_dialog).to_be_hidden()
            assert client.get('/api/snapshot').json()['groups']['clusters'][0][field] == 512
            client.put(f'/api/clusters/{local}',json={'name':'East Workloads','members':['east-gpu'],field:64}).raise_for_status()
            page.wait_for_function("state.snapshot.machines.find(node => node.id === 'east-gpu').idle_memory_configuration.cluster_conflict")
            page.locator('#host-rows [data-host=east-gpu]').first.click()
            page.locator('#locale-select').select_option('en')
            expect(page.locator('.page-title [data-remove-machine], .page-title [data-edit-assignees]')).to_have_count(0)
            page.get_by_role('button',name='Configure',exact=True).click()
            expect(machine_dialog.get_by_role('button',name='Edit assignees')).to_be_visible()
            expect(machine_dialog.locator('[name=room_id]')).to_have_value(east)
            expect(machine_dialog.locator('#machine-configuration-conflict')).to_contain_text('conflicting')
            expect(machine_dialog.locator('#machine-configuration-summary')).to_contain_text('128 MiB')
            machine_dialog.locator('[name=configuration_cluster_id]').select_option(across)
            page.locator('#machine-save').click()
            expect(machine_dialog).to_be_hidden()
            page.get_by_role('button',name='Configure',exact=True).click()
            expect(machine_dialog.locator('#machine-configuration-conflict')).to_be_hidden()
            expect(machine_dialog.locator('#machine-configuration-summary')).to_contain_text('512 MiB')
            expect(machine_dialog.locator('#machine-configuration-summary')).to_contain_text('Across Rooms')
            machine_dialog.locator(field_selector).fill('0')
            page.locator('#machine-save').click()
            page.get_by_role('button',name='Configure',exact=True).click()
            expect(machine_dialog.locator('#machine-configuration-summary')).to_contain_text('Local override')
            expect(machine_dialog.locator(field_selector)).to_have_value('0')
            machine_dialog.locator(field_selector).clear()
            page.locator('#machine-save').click()
            page.get_by_role('button',name='Configure',exact=True).click()
            expect(machine_dialog.locator('#machine-configuration-summary')).to_contain_text('512 MiB')
            assert machine_dialog.evaluate('dialog => dialog.scrollWidth <= dialog.clientWidth')
            select_height = machine_dialog.locator('select[name=room_id]').bounding_box()['height']
            assert select_height >= 44, select_height
            page.locator('[data-remove-machine]').click()
            expect(page.locator('#remove-dialog')).to_be_visible()
            assert not deletes
            page.locator('#remove-cancel').click()
            expect(machine_dialog).to_be_visible()
            page.locator('#machine-cancel').click()
            page.locator(f'.device-group-links [data-group-id="{across}"]').click()
            group_entry.click()
            page.locator('#group-remove').click()
            expect(group_dialog.locator('#group-delete-preview')).to_contain_text('east-gpu')
            expect(group_dialog.get_by_role('button',name='Confirm removal')).to_be_visible()
            assert not deletes
            page.locator('#group-cancel').click()
            assert not deletes and not errors, errors
            page.close()


def check_ssh_polling_configuration(browser):
    configuration = '/api/configuration'
    with TemporaryDirectory() as directory:
        config = Config(data_dir=Path(directory), ssh_poll_reuse=False)
        monitor = Monitor(config)
        with TestClient(create_app(config, monitor=monitor), base_url=ORIGIN) as client:
            page, errors = open_api_page(browser, client)
            page.set_viewport_size({'width':390,'height':844})
            entry = page.get_by_role('button', name='全局配置')
            dialog = page.locator('#global-configuration-dialog')
            select = dialog.get_by_label('SSH 巡检连接复用')
            summary = dialog.locator('#ssh-poll-reuse-summary')
            save = dialog.get_by_role('button', name='保存')
            error = dialog.get_by_role('alert')

            entry.click()
            expect(select).to_have_value('')
            expect(select.locator('option')).to_have_text(['使用配置文件设置','开启','关闭'])
            expect(summary).to_have_text('生效值 关闭（来源：配置文件）')
            select.select_option('true')
            dialog.get_by_role('button', name='取消').click()
            entry.click()
            expect(select).to_have_value('')
            assert client.get('/api/snapshot').json()['ssh_poll_reuse_configuration']['override'] is None

            select.select_option('true')
            with page.expect_response(lambda response: response.url.endswith(configuration)) as saved:
                save.click()
            assert saved.value.status == 200
            assert set(saved.value.request.post_data_json) == {'ssh_poll_reuse','configuration_revision'}
            expect(dialog).to_be_hidden()
            page.reload()
            entry.click()
            expect(select).to_have_value('true')
            expect(summary).to_have_text('生效值 开启（来源：页面全局配置）')
            assert dialog.evaluate('dialog => dialog.scrollWidth <= dialog.clientWidth')
            dialog.screenshot(path=OUT/'an261-ssh-configuration-zh.png')

            client.put(configuration, json={'idle_memory_tolerance_mib':448}).raise_for_status()
            select.select_option('')
            with page.expect_response(lambda response: response.url.endswith(configuration)) as stale:
                save.click()
            assert stale.value.status == 409
            expect(error).to_contain_text('已加载最新设置')
            expect(select).to_have_value('true')
            expect(dialog.locator('[name=idle_memory_tolerance_mib]')).to_have_value('448')

            with monitor.history.connect() as db:
                db.execute("""CREATE TRIGGER reject_ssh_browser BEFORE UPDATE OF ssh_poll_reuse ON global_configuration
                              BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END""")
            select.select_option('')
            with page.expect_response(lambda response: response.url.endswith(configuration)) as failed:
                save.click()
            assert failed.value.status == 503
            expect(error).to_contain_text('配置保存失败')
            expect(select).to_have_value('')
            expect(summary).to_have_text('生效值 开启（来源：页面全局配置）')
            with monitor.history.connect() as db:
                db.execute('DROP TRIGGER reject_ssh_browser')
            assert not errors, errors
            page.close()

        # Re-enter the API lifespan against the same database, then clear the override from the browser.
        with TestClient(create_app(config), base_url=ORIGIN) as client:
            page, errors = open_api_page(browser, client)
            page.locator('#locale-select').select_option('en')
            entry = page.get_by_role('button', name='Global configuration')
            dialog = page.locator('#global-configuration-dialog')
            select = dialog.get_by_label('SSH polling connection reuse')
            summary = dialog.locator('#ssh-poll-reuse-summary')
            entry.click()
            expect(select).to_have_value('true')
            expect(select.locator('option')).to_have_text(['Use configuration file setting','Enabled','Disabled'])
            expect(summary).to_have_text('Effective: Enabled (source: Global configuration page)')
            select.select_option('')
            with page.expect_response(lambda response: response.url.endswith(configuration)) as inherited:
                dialog.get_by_role('button', name='Save').click()
            assert inherited.value.status == 200 and inherited.value.request.post_data_json['ssh_poll_reuse'] is None
            expect(dialog).to_be_hidden()
            page.reload()
            entry.click()
            expect(select).to_have_value('')
            expect(summary).to_have_text('Effective: Disabled (source: Configuration file)')
            expect(dialog.locator('[name=idle_memory_tolerance_mib]')).to_have_value('448')
            dialog.screenshot(path=OUT/'an261-ssh-configuration-en.png')

            select.select_option('false')
            with page.expect_response(lambda response: response.url.endswith(configuration)) as disabled:
                dialog.get_by_role('button', name='Save').click()
            assert disabled.value.status == 200 and disabled.value.request.post_data_json['ssh_poll_reuse'] is False
            expect(dialog).to_be_hidden()
            entry.click()
            expect(select).to_have_value('false')
            expect(summary).to_have_text('Effective: Disabled (source: Global configuration page)')
            assert not errors, errors
            page.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--browser')
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.browser)
        check_overview_power(browser)
        check_machine_sources(browser)
        check_machine_detail_cards(browser)
        check_resources(browser)
        check_layered_configuration(browser)
        check_ssh_polling_configuration(browser)
        browser.close()
    print('PASS: three overview cards, deduplicated current and rated GPU power, verified machine and container source views, independent coverage, storage enrollment, synthetic capacity, persisted alerts, room/cluster management and navigation, '
          '24-hour chart samples and coverage, keyboard tabs and sorting, filters, narrow layout, persistent sidebar modes, projected memberships, and localized layered configuration with explicit deletion confirmation')
    print('PASS: AN-379 version, hostname/model/fallback, task and person chips, CPU/mixed GPU, unavailable and live throughput')
    print('PASS: AN-379 standalone People navigation, saved/closed and cancelled state, compact room tiles on 320px and desktop')
    print('PASS: localized SSH polling configuration, cancel, save, reload, stale edit, failed save, service restart, and restoration of JSON inheritance')
