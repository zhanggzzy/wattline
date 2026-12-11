import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shlex
import sqlite3
import subprocess
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from legacy_fixture import drop_grant_fixture_tables
from wattline.app import create_app
from wattline.config import Config, GlobalConfiguration, Machine, MachineSettings
from wattline.groups import ClusterSettings, ResourceLocation, RoomSettings
from wattline.history import History
from wattline.history_schema import SCHEMA_VERSION
from wattline.machine_views import SourceObservation
from wattline.managed_ssh import HostKey
from wattline.service import Monitor
from wattline.ssh_grant_helper import fingerprints, platform_keys
from wattline.ssh_grant_transport import connection_info
from wattline.ssh_grants import KEY_PREFIX, GrantError, GrantStore, ReconcileInput, ed25519
from wattline.ssh_platform import host_probe, monitored_options, probe_request
from wattline.ssh_public_key import person_public_key

BOOT = 'aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa'
REBOOT = 'bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb'


def probe_data(node, boot=BOOT, scope='host'):
    return {'host_id':node.expected_host_id, 'boot_id':boot, 'scope':scope,
            'container_id':'c'*64 if scope == 'container' else None, 'cpu_count':8}


def stored_observation(monitor, machine):
    with monitor.history.connect(read=True) as db:
        row = db.execute('SELECT boot,scope,container_id,at FROM machine_observations WHERE machine=?',
                         (machine.history_key,)).fetchone()
    return SourceObservation(*row) if row else None


def key(n):
    return 'ssh-ed25519 ' + base64.b64encode(KEY_PREFIX + bytes([n])*32).decode()


def target(n=9, host='host.example.test', port=2222):
    pub, fp = ed25519(key(n))
    return host, port, 'worker', pub, fp


@pytest.fixture
def local(tmp_path):
    now = [1_800_000_000_000]
    history = History(tmp_path,lambda:now[0])
    history.prepare()
    alice,bob,carol = [history.save_person(None,x) for x in ('Alice','Bob','Carol')]
    store = GrantStore(history)
    store.sync_projection({'machine':('id', ['machine',['machine'],True],True)})
    store.set_target('machine',target())
    keys = [store.add_key(p,*ed25519(key(i)),'laptop') for p,i in ((alice,1),(bob,2))]
    yield history,store,alice,bob,carol,keys,now
    history.close()


def save(store, people, source='machine', *, name='Fixture'):
    with store.transaction(read=True) as db:
        identity = store.source(db,source)['identity']
    return store.history.save_assignees(identity,people,provision=lambda db, key, old, new:
                                        store.assignment_saved(db,source,key,old,new,name))


def readd(store, people, source='machine'):
    assert save(store,[],source) is None
    return save(store,people,source)


async def stop_fixture_worker(monitor):
    worker = monitor.ssh_grants.worker
    worker.cancel()
    await asyncio.gather(worker,return_exceptions=True)


def wait_for_states(api, request, expected):
    for _ in range(120):
        states = api.get('/api/ssh-grants/requests/'+request).raise_for_status().json()['states']
        if states == expected:
            return
        time.sleep(.02)
    pytest.fail(f'dispatch states {states}, expected {expected}')


def unauthorized(exc, code):
    assert exc.value.code == code


def slot(store):
    return store.ledger()['slots'][0]


def cleared(slot, writer=False):
    return ReconcileInput(version=slot['version'],removed=True,writer_stopped=writer)


def test_migrate_v16_keeps_original_people_and_assignments(tmp_path):
    history = History(tmp_path)
    history.prepare()
    person = history.save_person(None,'Legacy')
    history.save_assignees('id',[person])
    with history.connect() as db:
        drop_grant_fixture_tables(db)
        db.execute('PRAGMA user_version=16')
    for _ in range(2):
        history.prepare()
        assert history.people_and_assignees() == ({person:'Legacy'},{'id':(person,)})
        assert GrantStore(history).ledger() == {'slots':[],'next_before':None}
        with history.connect(read=True) as db:
            assert db.execute('PRAGMA user_version').fetchone()[0] == SCHEMA_VERSION
    history.close()


def test_current_target_schema_has_verified_indexes(local):
    history,store,_,_,_,_,_ = local
    with history.connect(read=True) as db:
        cols = {row[1] for row in db.execute('PRAGMA table_info(ssh_grant_targets)')}
        assert {'verified','suspended','version'} <= cols and 'enabled' not in cols
        indexes = dict(db.execute(
            "SELECT name,sql FROM sqlite_master WHERE name IN ('ssh_grant_active_pin','ssh_grant_active_endpoint')"))
        assert len(indexes) == 2 and all('WHERE verified=1' in sql for sql in indexes.values())
    history.prepare()
    assert store.context('machine')['writable']


def test_fixed_probe_command_and_server_pinned_inputs():
    script = Path(host_probe.__file__).read_text(encoding='utf-8')
    sample = shlex.join(['python3','-c',script,'--monitor'])
    assert probe_request(sample) == ('sample',None)
    assert probe_request(sample+'-session 12.1') == ('session',12.1)
    assert probe_request(sample+'-session 400') is None
    assert probe_request(sample+' unexpected') is None
    assert probe_request(shlex.join(['python3','-c','print("fixture")','--monitor'])) is None
    args = SimpleNamespace(host_proc=Path('/proc'), host_machine_id=Path('/etc/machine-id'))
    assert monitored_options(args,{'mode':'ssh'})['host_proc'] == '/proc'
    with pytest.raises(ValueError,match='does not match'):
        monitored_options(args,{'mode':'ssh','host_machine_id':'/tmp/fixture'})


@pytest.mark.parametrize('suffix',['\n','\tcomment','\x00','\u202e','\u2028'])
def test_person_rejects_raw_input_even_when_key_itself_is_valid(suffix):
    with pytest.raises(ValueError):
        person_public_key(key(1)+suffix)


def test_marker_and_authorized_keys_parsing():
    fp = ed25519(key(1))[1]
    assert fingerprints(('command="/bin/echo hello world",from="127.0.0.1",restrict '+key(1)+' label').encode()) == {fp}
    with pytest.raises(ValueError):
        fingerprints((key(1)+'\ninvalid\n').encode())
    with pytest.raises(ValueError):
        fingerprints(('not-an-option '+key(1)).encode())
    with pytest.raises(ValueError):
        person_public_key('restrict '+key(1))
    result = connection_info('a',dict(zip(('host','port','account','host_key','host_fp'),
                                         target(host='2001:db8::1'))))
    assert result['known_hosts'].startswith('[2001:db8::1]:2222 ')
    assert result['command'].endswith('worker@2001:db8::1')
    assert 'StrictHostKeyChecking yes' in result['config']


@pytest.fixture(scope='module')
def generated_keys(tmp_path_factory):
    root = tmp_path_factory.mktemp('person-keys')

    def generate(kind, bits=()):
        filename = root/kind
        subprocess.run(['/usr/bin/ssh-keygen','-q','-t',kind,*bits,'-N','','-f',str(filename)],
                       check=True, timeout=10)
        return filename.with_suffix('.pub')

    paths = [generate('ed25519'), generate('rsa', ('-b','1024')), generate('ecdsa', ('-b','256'))]
    fingerprints = {}
    for path in paths:
        output = subprocess.check_output(['/usr/bin/ssh-keygen','-l','-E','sha256','-f',str(path)], timeout=5)
        fingerprints[path.stem] = output.decode().split()[1]
    subprocess.run(['/usr/bin/ssh-keygen','-q','-s',str(root/'ed25519'),'-I','local-fixture',str(paths[-1])],
                   check=True, timeout=5)
    return ({path.stem:path.read_text().rstrip('\n') for path in paths}, fingerprints,
            (root/'ecdsa-cert.pub').read_text().rstrip('\n'), (root/'rsa').read_text())


def test_mixed_sources_share_fingerprints_and_allow_preexisting_manual_cert(generated_keys):
    keys, expected, cert, _ = generated_keys
    normalized = dict(person_public_key(line) for line in keys.values())
    assert set(normalized.values()) == set(expected.values())
    ed_key = keys['ed25519']
    assert person_public_key(ed_key) == ed25519(ed_key)
    manual = '# fixture\n' + '\n'.join(keys.values()) + '\nrestrict\t'+keys['rsa'] + '\n'+cert+'\n'
    assert fingerprints(manual.encode()) == set(expected.values())
    assert fingerprints((cert+'\n').encode()) == {expected['ecdsa']}
    marker = 'wattline:'+'a'*32+':1:'
    content = ''.join(f'{key} {marker}{i}\n' for i,key in enumerate(normalized,1)).encode()
    assert platform_keys(content) == {fp:marker+str(i) for i,fp in enumerate(normalized.values(),1)}
    with pytest.raises(ValueError):
        platform_keys(content+content)
    with pytest.raises(ValueError):
        platform_keys(f'{cert.rsplit(" ",1)[0]} {marker}4\n'.encode())


def test_batch_fails_when_keygen_skips_damaged_body(generated_keys):
    keys, _, _, _ = generated_keys
    kind, blob, _ = keys['ecdsa'].split(' ',2)
    bad = kind+' '+base64.b64encode(base64.b64decode(blob)+b'extra').decode()
    with pytest.raises(ValueError):
        person_public_key(bad)
    with pytest.raises(ValueError):
        fingerprints((keys['rsa']+'\n'+bad+'\n'+keys['ed25519']).encode())


def test_preexisting_ed25519_queue_and_fingerprint_survive_reopen(local):
    history,store,alice,_,_,keys,_ = local
    save(store,[alice])
    history.close()
    history.prepare()
    reopened = GrantStore(history)
    job = reopened.begin()
    assert (job['key'],job['fingerprint']) == (keys[0]['public_key'],keys[0]['fingerprint'])
    assert person_public_key(job['key']) == (job['key'],job['fingerprint'])
    assert platform_keys(f"{job['key']} {job['marker']}\n".encode()) == {job['fingerprint']:job['marker']}


def test_general_key_api_semantics_and_digest_dedup(tmp_path, generated_keys):
    keys, expected, cert, private = generated_keys
    cfg = Config(data_dir=tmp_path)
    with TestClient(create_app(cfg),base_url='http://127.0.0.1',client=('127.0.0.1', 50000)) as api:
        alice,bob = [api.post('/api/people',json={'name':n}).json()['id'] for n in ('Alice','Bob')]
        route = f'/api/ssh-grants/keys/{alice}'
        for kind, line in keys.items():
            result = api.post(route,json={'public_key':line})
            assert result.status_code == 201, result.text
            assert result.json()['fingerprint'] == expected[kind]
            assert result.json()['public_key'] == ' '.join(line.split()[:2])
        kind, blob, _ = keys['rsa'].split(' ',2)
        alternate = f'  {kind}  {blob}  other device  '
        assert api.post(route,json={'public_key':alternate}).json()['detail']['code'] == 'key_duplicate'
        assert api.post(f'/api/ssh-grants/keys/{bob}',json={'public_key':alternate}).json()['detail']['code'] == 'key_owned'
        for bad in (private, cert, keys['rsa']+'\n'+keys['ecdsa'], 'restrict '+keys['rsa'],
                    f'ssh-ed25519 {blob}', f'{kind} {blob[:-4]}', f'{kind} !@#$', 'not a key'):
            result = api.post(route,json={'public_key':bad+' non-reflected-fixture'})
            assert result.status_code == 422
            assert result.json() == {'detail':{'code':'invalid_public_key'}}
        assert len(api.get(route).json()['keys']) == 3


def test_assignment_rollback_and_repeated_or_concurrent_save(local):
    history,store,alice,bob,_,keys,_ = local
    history.save_assignees('id',[alice])
    with history.connect() as db:
        db.execute("""CREATE TRIGGER test_abort BEFORE INSERT ON ssh_grant_jobs
                    BEGIN SELECT RAISE(ABORT,'synthetic'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        save(store,[alice,bob])
    assert history.people_and_assignees()[1]['id'] == (alice,)
    assert not store.ledger()['slots']
    with history.connect() as db:
        db.execute('DROP TRIGGER test_abort')
    with ThreadPoolExecutor(2) as executor:
        first, second = [f.result() for f in [executor.submit(save,store,[alice,bob]) for _ in range(2)]]
    queued, = [result for result in (first,second) if result]
    assert len(queued['jobs']) == 1
    assert save(store,[bob,alice]) is None
    assert store.begin()['fingerprint'] == keys[1]['fingerprint']
    assert store.begin() is None


def test_concurrent_people_and_queue_replacement_respect_assignment_occurrence(local):
    _,store,alice,bob,_,keys,_ = local
    a = save(store,[alice])
    b = save(store,[alice,bob])
    assert save(store,[bob]) is None
    again = save(store,[alice,bob])
    assert store.request_states(a['request_id']) == {'cancelled':1}
    assert store.begin()['job'] == b['jobs'][0]
    assert store.begin()['job'] == again['jobs'][0]
    assert store.begin() is None


def test_v18_migration_drops_tokens_but_preserves_real_attempts(local):
    history,store,alice,bob,_,_,_ = local
    save(store,[alice,bob])
    store.finish(store.begin()['job'],'written')
    with history.connect() as db:
        db.execute('DROP INDEX ssh_grant_job_request')
        db.execute('CREATE TABLE ssh_grant_previews (id TEXT PRIMARY KEY,expires INTEGER,state TEXT)')
        db.execute("INSERT INTO ssh_grant_previews VALUES ('old',100,'{}')")
        job_id, raw = db.execute("SELECT id,authorization FROM ssh_grant_jobs WHERE state='queued'").fetchone()
        auth = json.loads(raw)
        del auth['assignment_span']
        auth['assignment_revision'] = store.assignment_revision(db,'id')
        db.execute('UPDATE ssh_grant_jobs SET authorization=? WHERE id=?',(json.dumps(auth),job_id))
        db.execute('PRAGMA user_version=18')
    history.close()
    history.prepare()
    store = GrantStore(history)
    with history.connect(read=True) as db:
        assert db.execute('PRAGMA user_version').fetchone()[0] == SCHEMA_VERSION
        assert db.execute("SELECT 1 FROM sqlite_master WHERE name='ssh_grant_previews'").fetchone() is None
    assert [row['person_id'] for row in store.usage({}, {})] == [alice]
    assert store.begin()['job'] == job_id


@pytest.mark.parametrize('cause',['assignment','key','binding','projection'])
def test_queued_stops_without_send(local,cause):
    history,store,alice,_,_,keys,_ = local
    save(store,[alice])
    if cause == 'assignment':
        history.save_assignees('id',[])
        history.save_assignees('id',[alice])
    if cause == 'key':
        store.switch_key(alice,keys[0]['id'],False)
    if cause == 'binding':
        store.forget_target('machine')
    if cause == 'projection':
        store.sync_projection({'machine':('id',['machine',['machine'],False],False)})
        store.sync_projection({'machine':('id',['machine',['machine'],True],True)})
        assert store.context('machine')['target']['suspended']
    assert store.begin() == {}
    assert slot(store)['status'] == 'cancelled'
    assert slot(store)['attempts'][0]['sending_at'] is None


@pytest.mark.parametrize('outcome',['disconnect','restart'])
def test_sending_locks_reconciliation_and_keeps_possible_residue(local,outcome):
    history,store,alice,_,_,_,_ = local
    save(store,[alice])
    sending = store.begin()
    current = slot(store)
    assert history.save_assignees('id',[]) is None
    assert store.dispatch_check(sending['job']) is None
    with pytest.raises(GrantError) as ex:
        store.reconcile(current['id'],current['version'],cleared(current))
    unauthorized(ex,'ledger_stale')
    if outcome == 'restart':
        store.recover()
        store.finish(sending['job'],'written')  # stale result cannot replace the recovered outcome
    else:
        store.finish(sending['job'],'possible')
    assert store.begin() is None
    assert slot(store)['status'] == 'possible'
    assert readd(store,[alice])['problems'] == ['grant_uncertain']
    assert not store.usage({}, {})
    current = slot(store)
    result = store.reconcile(current['id'],current['version'],evidence={'platform':False,'external':False})
    assert result['status'] == 'possible'
    with pytest.raises(GrantError) as ex:
        store.reconcile(result['id'],result['version'],cleared(result))
    unauthorized(ex,'writer_stop_required')
    assert store.reconcile(result['id'],result['version'],cleared(result,True))['status'] == 'removed'


def test_readd_dedup_failure_retry_and_bilateral_usage(local):
    _,store,alice,bob,_,_,_ = local
    store.add_key(alice,*ed25519(key(4)),'second')
    save(store,[alice,bob])
    assert not store.usage({}, {})
    store.finish(store.begin()['job'],'written',True)
    store.finish(store.begin()['job'],'written')
    store.finish(store.begin()['job'],'external',True)
    projection = {'id':('machine','Live name','id')}
    pair, = store.usage(projection,{alice:'Alice'},person=alice)
    assert pair == {'machine_id':'machine','machine_key':store.context('machine')['generation'],'machine_name':'Live name',
                    'person_id':alice,'person_name':'Alice','last_delivered_at':store.clock(),'last_released_at':None}
    assert store.usage(projection,{alice:'Alice'},identities=('id',)) == [pair]
    assert not store.usage(projection,{},person=bob)
    assert save(store,[]) is None
    pair['last_released_at'] = store.clock()
    assert store.usage(projection,{},person=alice) == [pair]
    assert readd(store,[alice,bob])['already_handled'] == 3
    assert store.begin() is None
    row = next(row for row in store.ledger(alice)['slots'] if row['status']=='written')
    store.reconcile(row['id'],row['version'],cleared(row))
    retry = readd(store,[alice])
    assert len(retry['jobs']) == 1
    store.finish(store.begin()['job'],'failed')
    assert store.usage(projection,{},person=alice) == [pair]
    retry2 = readd(store,[alice])
    assert retry2['jobs'] != retry['jobs']
    store.finish(store.begin()['job'],'written')


def test_usage_timeline_only_uses_recorded_dates_and_stable_pair_ids(local):
    history,store,alice,bob,_,_,now = local
    t0 = now[0]
    store.sync_projection({'machine':('id',['machine',['machine'],True],True),
                           'other':('id2',['other',['other'],True],True)})
    store.set_target('other',target(n=8,host='other.invalid'))
    projection = {'id':('machine','Same name','id'),'id2':('other','Same name','id2')}
    selected = save(store,[alice])
    now[0] += 1000
    store.finish(store.begin()['job'],'written')
    now[0] += 1000
    save(store,[])
    now[0] += 1000
    assert save(store,[alice])['already_handled'] == 1
    assert store.begin() is None and store.request_states(selected['request_id']) == {'written':1}
    # Identical machine and renamed person labels cannot cross-associate stored occurrences.
    save(store,[alice,bob],'other')
    store.finish(store.begin()['job'],'written')
    store.finish(store.begin()['job'],'external',True)
    history.save_person(alice,'Alice renamed')
    rows = {pair['machine_id']:pair for pair in store.usage(projection,{alice:'Alice renamed'},person=alice)}
    assert rows['machine']['person_name'] == 'Alice renamed'
    assert rows['machine']['last_delivered_at'] == t0+1000
    assert rows['machine']['last_released_at'] == t0+2000
    assert rows['other']['last_released_at'] is None
    assert store.usage(projection,{alice:'Alice renamed'},identities=('id',)) == [rows['machine']]
    page = store.usage_timeline(('id',),alice,None,2)
    assert (page['oldest_at'],page['latest_at']) == (t0,t0+3000)
    active, released = page['events']
    assert (active['at'],active['type'],active['span']['start'],active['span']['end']) == (
        t0+3000,'assigned',t0+3000,None)
    assert (released['at'],released['type'],released['span']['start'],released['span']['end']) == (
        t0+2000,'released',t0,t0+2000)
    assert active['span']['id'] != released['span']['id']
    older = store.usage_timeline(('id',),alice,tuple(map(int,page['next_before'].split(':'))),2)
    assert older['events'] == [{'at':t0+1000,'type':'delivered'},
                               {'at':t0,'type':'assigned','span':released['span']}]
    assert page['undated_open'] is False
    assert older['next_before'] is None
    with pytest.raises(GrantError) as ex:
        store.usage_timeline(('id2',),bob,None,50)
    unauthorized(ex,'usage_missing')

    # A migrated baseline span can have an observed end without a known start.
    with history.connect() as db:
        db.execute("""UPDATE resource_assignment_spans SET started_at=NULL,start_known=0,observed_baseline_at=?
                      WHERE resource_key='id' AND person_id=? AND ended_at IS NOT NULL""", (t0,alice))
    timeline = store.usage_timeline(('id',),alice,None,50)
    assert [item['type'] for item in timeline['events']] == ['assigned','released','delivered']
    assert timeline['oldest_at'] == t0+1000
    assert timeline['events'][1]['span'] == {'id':released['span']['id'],'start':None,'end':t0+2000}
    with history.connect() as db:
        db.execute("""UPDATE resource_assignment_spans SET started_at=NULL,start_known=0,observed_baseline_at=?
                      WHERE resource_key='id' AND person_id=? AND ended_at IS NULL""", (t0+3000,alice))
    undated = store.usage_timeline(('id',),alice,None,50)
    assert undated['undated_open'] is True
    assert [item['type'] for item in undated['events']] == ['released','delivered']


def test_old_idempotent_receipt_is_not_a_second_dated_write(local):
    history,store,alice,_,_,_,now = local
    t0 = now[0]
    save(store,[alice])
    store.finish(store.begin()['job'],'written')
    with history.connect() as db:
        db.execute("UPDATE ssh_grant_jobs SET authorization=?",(json.dumps({'assignment_revision':1}),))
        # Simulate two otherwise indistinguishable receipts from the pre-v19 resend API.
        db.execute("""INSERT INTO ssh_grant_jobs(slot,request_id,key_id,public_key,authorization,state,queued_at,finished_at)
                      SELECT slot,request_id,key_id,public_key,authorization,state,?,? FROM ssh_grant_jobs""",
                   (t0+1000,t0+2000))
    pair, = store.usage({}, {}, person=alice)
    assert pair['last_delivered_at'] == t0
    timeline = store.usage_timeline(('id',),alice,None,50)
    assert [item for item in timeline['events'] if item['type']=='delivered'] == [{'type':'delivered','at':t0}]


def test_rebind_preserves_history_and_external_removal_releases_deleted_owner(local):
    history,store,alice,bob,_,keys,_ = local
    save(store,[alice])
    store.finish(store.begin()['job'],'external',True)
    old = slot(store)
    store.set_target('machine',target(port=2223))
    assert readd(store,[alice])['problems'] == ['prior_target_requires_review']
    history.save_assignees('id',[])
    history.delete_person(alice)
    with pytest.raises(GrantError) as ex:
        store.add_key(bob,*ed25519(key(1)),'')
    unauthorized(ex,'key_owned')
    assert store.ledger(alice,['machine'])['slots'][0]['person_name'] == 'Alice'
    assert store.reconcile(old['id'],old['version'],cleared(old))['status'] == 'removed'
    store.add_key(bob,*ed25519(key(1)),'')
    save(store,[bob])
    assert {record['port'] for record in store.ledger()['slots']} == {2222,2223}
    store.sync_projection({})
    store.sync_projection({'machine':('id',['machine',['machine'],True],True)})
    assert store.context('machine')['target'] is None
    assert store.context('machine')['generation'] != old['generation']
    assert store.ledger(alice)['slots'][0]['marker'] == old['marker']


def test_merge_multiple_bindings_are_disabled_and_never_inherited(local):
    _,store,alice,_,_,_,_ = local
    store.sync_projection({'machine':('id',['machine',['machine'],True],True),
                           'other':('id2',['other',['other'],True],True)})
    with pytest.raises(GrantError) as ex:
        store.set_target('other',target(host='different.example.test'))
    unauthorized(ex,'target_duplicate')
    store.set_target('other',target(n=12,host='different.example.test'))
    save(store,[alice])
    store.sync_projection({'machine':('id',['machine',['machine','other'],True],True),
                           'other':('id2',['machine',['machine','other'],True],False)})
    assert readd(store,[alice])['problems'] == ['target_ambiguous']
    store.forget_target('other')
    assert store.context('machine')['writable']
    assert store.begin() == {}


def test_direct_http_assignment_and_canvas_share_queue_and_usage(tmp_path):
    node = Machine(id='fixture',mode='ssh',ssh_alias='fixture.invalid',expected_host_id='a'*32)
    cfg = Config(data_dir=tmp_path,machines=(node,))
    monitor = Monitor(cfg)
    monitor.start_sampler = lambda *_: None
    calls = []
    async def fixture_ssh(_monitor, target, **request):
        calls.append(request)
        if request.get('verify_endpoint'):
            if target['host'] != 'fixture.invalid':
                return {'state':'failed'}
            return {'state':'observed','external':True,'platform':False}
        return {'state':'written','external':False,'platform':True}
    monitor.ssh_grants.ssh = fixture_ssh
    auth = {'host':'fixture.invalid','port':2222,'account':'worker','host_key':key(9)}
    address = 'http://192.0.2.2:8090'
    same_origin = {'origin':address,'sec-fetch-site':'same-origin'}
    app = create_app(cfg,monitor=monitor)
    with TestClient(app,base_url=address,client=('192.0.2.3',50000),headers=same_origin) as api:
        def canvas(client, ids, headers=None, expected=None):
            current, = client.get('/api/snapshot').json()['machines']
            return client.post('/api/allocations/batch',headers=headers,json={'edits':[
                {'id':'fixture','expected_resource_revision':expected or current['resource_revision'],'person_ids':ids},
            ]})
        assert api.get('/api/snapshot').json()['ssh_grants'] == {'has_history':False}
        a,b = [api.post('/api/people',json={'name':x}).json()['id'] for x in ('A','B')]
        path = '/api/machines/fixture/assignees'
        for person, n in ((a,1),(b,2)):
            api.post(f'/api/ssh-grants/keys/{person}',json={'public_key':key(n)}).raise_for_status()
        failed = api.put(path,json={'person_ids':[a]}).raise_for_status().json()
        assert failed['ssh_provisioning']['problems'] == ['target_ineligible']
        assert failed['assigned_users'][0]['id'] == a and not calls
        target_path = '/api/ssh-grants/targets/fixture'
        assert api.put(target_path,json=auth).json()['detail']['code'] == 'target_ineligible'
        monitor.source_observations['fixture'] = SourceObservation(BOOT,'host',None,monitor.clock())
        for payload in (auth | {'enabled':True},auth | {'verified':True},auth | {'account':'root'}):
            assert api.put(target_path,json=payload).status_code == 422
        assert not calls
        assert api.put(target_path,json=auth | {'host':'unsupported.invalid'}).json()['detail']['code'] == 'target_endpoint_unavailable'
        api.put(target_path,json=auth).raise_for_status()
        assert len(calls) == 2 and all(call.get('verify_endpoint') and 'key' not in call for call in calls)
        assert 'ssh_provisioning' not in api.put(path,json={'person_ids':[a]}).json()
        api.put(path,json={'person_ids':[]}).raise_for_status()
        key_path = f'/api/ssh-grants/keys/{a}'
        denied = (
            ({'origin':'http://other.invalid'},403),
            ({'sec-fetch-site':'cross-site'},403),
            ({'host':'unapproved.invalid'},400),
            ({'content-type':'text/plain'},415),
        )
        for headers, status in denied:
            assert api.post(key_path,json={'public_key':key(3)},headers=headers).status_code == status
            assert api.put(target_path,json=auth,headers=headers).status_code == status
            assert api.put(path,json={'person_ids':[b]},headers=headers).status_code == status
            assert canvas(api,[b],headers).status_code == status
        assert len(api.get(key_path).json()['keys']) == 1
        assert not api.get('/api/snapshot').json()['machines'][0]['assigned_users']
        assert not api.get('/api/ssh-grants/history').json()['slots']
        assert len(calls) == 2
        assert api.post('/api/ssh-grants/previews/fixture',json={}).status_code == 404
        assert api.post('/api/ssh-grants/confirm',json={}).status_code == 404
        saved = api.put(path,json={'person_ids':[a]}).raise_for_status().json()['ssh_provisioning']
        committed, = api.get('/api/snapshot').json()['machines']
        current = committed['resource_revision']
        from_canvas = canvas(api,[a,b],expected=current).raise_for_status().json()['resources'][0]['ssh_provisioning']
        assert canvas(api,[a,b],expected=current).status_code == 409
        assert len(saved['jobs']) == len(from_canvas['jobs']) == 1
        wait_for_states(api,saved['request_id'],{'written':1})
        wait_for_states(api,from_canvas['request_id'],{'written':1})
        assert {call.get('key') for call in calls[2:]} == {key(1),key(2)}
        assert len(calls) == 4
        api.put(path,json={'person_ids':[]}).raise_for_status()
        assert len(calls) == 4
        assert set(pair['person_id'] for pair in api.get('/api/ssh-grants/usage?source=fixture').json()['pairs']) == {a,b}
        assert api.get(f'/api/ssh-grants/usage?person={a}').json()['pairs'][0]['machine_id'] == 'fixture'
        snapshot = api.get('/api/snapshot').json()
        assert snapshot['machines'][0]['ssh_grant_people_count'] == 2
        assert [p['ssh_grant_machine_count'] for p in snapshot['people']] == [1,1]


def test_canvas_batch_rolls_back_every_edit_if_grant_cannot_enqueue(tmp_path):
    machines = tuple(Machine(id=id,mode='ssh',ssh_alias=f'{id}.invalid',expected_host_id=c*32)
                     for id,c in (('first','a'),('second','b')))
    config = Config(data_dir=tmp_path,machines=machines)
    monitor = Monitor(config)
    monitor.start_sampler = lambda *_: None

    async def mock_ssh(_monitor,_target,**options):
        assert options.get('verify_endpoint') and 'key' not in options
        return {'state':'observed','external':True,'platform':False}

    monitor.ssh_grants.ssh = mock_ssh
    app = create_app(config,monitor=monitor)
    with TestClient(app,base_url='http://127.0.0.1',client=('127.0.0.1',50000)) as api:
        monitor.source_observations['first'] = SourceObservation(BOOT,'host',None,monitor.clock())
        monitor.source_observations['second'] = SourceObservation(REBOOT,'host',None,monitor.clock())
        api.put('/api/ssh-grants/targets/second',json={
            'host':'second.invalid','account':'worker','host_key':key(8),
        }).raise_for_status()
        id = api.post('/api/people',json={'name':'Atomic test'}).raise_for_status().json()['id']
        api.post(f'/api/ssh-grants/keys/{id}',json={'public_key':key(1)}).raise_for_status()
        with monitor.history.connect() as db:
            db.execute("""CREATE TRIGGER fail_queue BEFORE INSERT ON ssh_grant_jobs
                    BEGIN SELECT RAISE(ABORT,'synthetic'); END""")
        edits = [{'id':row['id'],'expected_resource_revision':row['resource_revision'],'person_ids':[id]}
                 for row in api.get('/api/snapshot').json()['machines']]
        assert api.post('/api/allocations/batch',json={'edits':edits}).status_code == 503
        assert all(not row['assigned_users'] for row in api.get('/api/snapshot').json()['machines'])
        assert not api.get('/api/ssh-grants/history').json()['slots']
        with monitor.history.connect(read=True) as db:
            assert not db.execute("SELECT 1 FROM ssh_grant_audit WHERE action='assignment_grants'").fetchone()


@pytest.mark.parametrize('entry',['basic','private_https'])
def test_existing_site_admission_applies_to_ssh_writes(tmp_path,entry):
    if entry == 'basic':
        password = tmp_path/'test-http-password'
        password.write_text('ephemeral-fixture\n')
        config = Config(data_dir=tmp_path,viewer_password_file=password)
        base, peer = 'http://192.0.2.2', ('192.0.2.3',50000)
        accepted = {'authorization':'Basic '+base64.b64encode(b'monitor:ephemeral-fixture').decode()}
        denied = 401
    else:
        hostname = 'fixture.example.ts.net'
        config = Config(data_dir=tmp_path,server={'host':hostname})
        base, peer = 'https://'+hostname, ('127.0.0.1',50000)
        accepted = {'origin':base,'x-forwarded-proto':'https'}
        denied = 403
    with TestClient(create_app(config),base_url=base,client=peer) as api:
        assert api.get('/api/snapshot').status_code == denied
        assert api.get('/api/snapshot',headers=accepted).json()['ssh_grants'] == {'has_history':False}
        person = api.post('/api/people',json={'name':'Fixture'},headers=accepted).json()['id']
        key_path = f'/api/ssh-grants/keys/{person}'
        payload = {'public_key':key(1)}
        forged = {'x-forwarded-for':'127.0.0.1','x-forwarded-proto':'https'}
        assert api.post(key_path,json=payload,headers=forged).status_code == denied
        if entry == 'private_https':
            assert api.post(key_path,json=payload,headers=accepted | {'tailscale-funnel-request':'1'}).status_code == 403
            assert api.post(key_path,json=payload,headers=accepted | {'host':'unapproved.invalid'}).status_code == 400
            remote = TestClient(api.app,base_url=base,client=('192.0.2.3',50100))
            assert remote.post(key_path,json=payload,headers=accepted | forged).status_code == 403
        assert api.get(key_path,headers=accepted).json() == {'keys':[]}
        assert api.post(key_path,json=payload,headers=accepted).status_code == 201


@pytest.mark.parametrize('trust', ['valid','missing','wrong','changed','unavailable'])
def test_first_assignment_verifies_managed_endpoint_without_client_setup(tmp_path,trust):
    host = 'fixture.invalid'
    node = Machine(id='fixture',mode='ssh',ssh_alias=host,ssh_user='worker',
                   ssh_auth_mode='managed',expected_host_id='a'*32)
    cfg = Config(data_dir=tmp_path,machines=(node,))
    monitor = Monitor(cfg)
    monitor.start_sampler = lambda *_: None
    calls = []
    pin = HostKey.parse(host,*key(9).split())
    wrong = HostKey.parse(host,*key(8).split())

    async def check(_monitor, destination, **request):
        calls.append(request)
        assert destination == dict(zip(('host','port','account','host_key','host_fp'),target(host=host,port=22)))
        if 'key' in request:
            assert trust == 'valid'
            return {'state':'written','external':False,'platform':True}
        assert request['verify_endpoint']
        if trust == 'changed':
            monitor.ssh_pins[node.history_key] = wrong.fingerprint
        return {'state':'failed'} if trust == 'unavailable' else {'state':'observed','external':True,'platform':False}

    monitor.ssh_grants.ssh = check
    address = 'http://127.0.0.1'
    app = create_app(cfg,monitor=monitor)
    targets = '/api/ssh-grants/targets/fixture'
    path = '/api/machines/fixture/assignees'
    with TestClient(app,base_url=address,client=('127.0.0.1',50000)) as api:
        if trust != 'missing':
            monitor.managed_ssh.remember(wrong if trust == 'wrong' else pin)
        monitor.ssh_pins[node.history_key] = pin.fingerprint
        person = api.post('/api/people',json={'name':'Fixture'}).raise_for_status().json()['id']
        api.post(f'/api/ssh-grants/keys/{person}',json={'public_key':key(1)}).raise_for_status()
        people = {'person_ids':[person]}
        assert api.put(path,json=people).json()['ssh_provisioning']['problems'] == ['target_ineligible']
        monitor.source_observations['fixture'] = SourceObservation(BOOT,'host',None,monitor.clock())
        context = api.get(targets).raise_for_status().json()
        assert context['eligible'] and context['target'] is None
        assert context['can_verify_on_assignment'] == (trust not in ('missing','wrong'))
        assert not calls
        api.put(path,json={'person_ids':[]}).raise_for_status()
        first = api.put(path,json=people).raise_for_status().json()['ssh_provisioning']
        if trust in ('missing','wrong'):
            assert first['problems'] == ['target_verification_required'] and not calls
        else:
            wait_for_states(api,first['request_id'],{'written' if trust=='valid' else 'failed':1})
            assert len(calls) == (2 if trust=='valid' else 1)
        assert bool(api.get(targets).json()['target']) == (trust=='valid')
        used = api.get(f'/api/ssh-grants/usage?person={person}').json()['pairs']
        assert bool(used) == (trust=='valid')
        assert 'ssh_provisioning' not in api.put(path,json=people).json()
        if trust == 'valid':
            api.delete(targets,headers={'content-type':'application/json'}).raise_for_status()
            api.put(path,json={'person_ids':[]}).raise_for_status()
            assert api.put(path,json=people).json()['ssh_provisioning']['problems'] == ['target_verification_required']
            assert len(calls) == 2


def test_host_pin_change_keeps_old_identity_even_when_address_is_reused(local):
    _,store,alice,_,_,_,_ = local
    save(store,[alice])
    old_job = store.begin()
    store.set_target('machine',target(n=8))
    assert readd(store,[alice])['problems'] == ['grant_in_flight']
    store.finish(old_job['job'],'written')
    assert readd(store,[alice])['problems'] == ['prior_target_requires_review']
    old = slot(store)
    store.reconcile(old['id'],old['version'],cleared(old))
    readd(store,[alice])
    assert {record['host_fp'] for record in store.ledger()['slots']} == {target()[-1],target(n=8)[-1]}


async def test_real_projection_epoch_and_sending_recheck(tmp_path):
    host = Machine(id='z',mode='ssh',ssh_alias='host.invalid',expected_host_id='a'*32)
    second = Machine(id='a',mode='ssh',ssh_alias='container.invalid',expected_host_id='b'*32)
    cfg = Config(data_dir=tmp_path,machines=(host,second))
    monitor = Monitor(cfg)
    monitor.start_sampler = lambda *_: None
    await monitor.load_registry()
    await stop_fixture_worker(monitor)
    try:
        grants = monitor.ssh_grants
        store = grants.store
        with pytest.raises(GrantError) as ex:
            store.set_target('z',target())
        unauthorized(ex,'target_ineligible')
        now = monitor.clock()
        await grants.observe(host,SourceObservation(BOOT,'host',None,now))
        await grants.observe(second,SourceObservation(BOOT,'container','b'*64,now))
        store.set_target('z',target())
        person = (await monitor.save_person('Temporary'))['id']
        store.add_key(person,*ed25519(key(1)),'')
        save(store,[person],'z',name='Temporary machine')
        await grants.observe(host,SourceObservation(BOOT,'host',None,now+1))
        job = store.begin()
        assert job['job'] and store.dispatch_check(job['job'])
        await grants.observe(second,SourceObservation(BOOT,'host',None,now+2))
        assert monitor.machine_sources('z')[0].id == 'a'
        assert not store.context('z')['writable']
        await grants.observe(second,SourceObservation(BOOT,'container','b'*64,now+3))
        assert store.context('z')['target']['suspended']
        assert not store.dispatch_check(job['job'])
        async def never(*_a,**_kw):
            pytest.fail('must not connect after persistent authorization changed')
        grants.ssh = never
        await grants.execute(job)
        assert slot(store)['status'] == 'cancelled'
        # Remove and access the same record by either surviving or deleted side.
        await monitor.remove('z')
        await monitor.delete_person(person)
        record = store.ledger(person,['z'],query='Temporary machine')['slots'][0]
        assert record['person_name']=='Temporary' and record['status']=='cancelled'
        assert store.ledger(query=record['fingerprint'])['slots'][0]['id']==record['id']
    finally:
        await monitor.close()


@pytest.mark.parametrize('layer', ['global', 'room', 'cluster'])
async def test_monitor_publishes_grant_observation_with_idle_override(tmp_path, layer):
    host = Machine(id='host',mode='ssh',ssh_alias='host.invalid',expected_host_id='a'*32)
    peer = Machine(id='peer',mode='ssh',ssh_alias='peer.invalid',expected_host_id='b'*32)
    now = 1_800_000_000_000
    boot, scope = BOOT, 'host'

    async def collect(probe):
        if probe.id == host.id:
            assert probe is not host and probe.idle_memory_tolerance_mib == 512
            return probe_data(probe, boot, scope)
        return probe_data(probe, REBOOT, 'container')

    monitor = Monitor(Config(data_dir=tmp_path,machines=(host,peer)),collect,lambda:now)
    monitor.start_sampler = lambda *_: None
    await monitor.load_registry()
    await stop_fixture_worker(monitor)
    store = monitor.ssh_grants.store

    async def sample(source):
        nonlocal now
        now += 1_000
        result = await monitor.observe(monitor.machines[source.id])
        assert result['status'] == 'normal'
        assert result['source_observation'] == monitor.source_observations.get(source.id)
        assert stored_observation(monitor, source) == result['source_observation']
        return result

    try:
        if layer == 'global':
            await monitor.configure_global(GlobalConfiguration(idle_memory_tolerance_mib=512))
        elif layer == 'room':
            room = await monitor.save_group('room',RoomSettings(name='Fixture',idle_memory_tolerance_mib=512))
            await monitor.place_resource(host.id,ResourceLocation(room_id=room['id']))
        else:
            await monitor.save_group('cluster',ClusterSettings(name='Fixture',members=(host.id,),
                                                               idle_memory_tolerance_mib=512))
        assert monitor.machines[host.id].idle_memory_tolerance_mib == 256
        assert not store.context(host.id)['eligible']
        result = await sample(host)
        assert result['sample_idle_memory_configuration']['source']['scope'] == layer
        assert store.context(host.id)['eligible']
        store.set_target(host.id,target())
        person = (await monitor.save_person('Temporary'))['id']
        store.add_key(person,*ed25519(key(1)),'')
        save(store,[person],host.id)

        # A standalone reboot changes persisted observations but not the grant projection.
        boot = REBOOT
        await sample(host)
        assert store.begin()['job']
        await sample(peer)
        assert monitor.machine_sources(host.id) == [host, peer]
        assert store.context(host.id)['sources'] == sorted((host.id,peer.id))
        assert store.context(host.id)['writable']
        assert not store.context(peer.id)['eligible']

        # Changing scope on the same boot revokes eligibility and suspends the binding.
        scope = 'container'
        await sample(host)
        assert not store.context(host.id)['eligible']
        assert store.context(host.id)['target']['suspended']
        boot, scope = BOOT, 'host'
        await sample(host)
        assert monitor.machine_sources(host.id) == [host]
        assert store.context(host.id)['sources'] == [host.id]
        assert store.context(host.id)['eligible']
        assert not store.context(host.id)['writable']  # Explicit re-enable is still required.
    finally:
        await monitor.close()


@pytest.mark.parametrize('change', ['updated','deleted','reregistered'])
async def test_scheduled_monitor_discards_observation_from_superseded_registration(tmp_path, change):
    host = Machine(id='host',mode='ssh',ssh_alias='host.invalid',expected_host_id='a'*32)
    now = 1_800_000_000_000
    started, release = asyncio.Event(), asyncio.Event()
    is_delayed = False

    async def collect(node):
        if is_delayed:
            started.set()
            await release.wait()
        return probe_data(node)

    async def one_sample(_delay):
        if started.is_set():
            raise asyncio.CancelledError

    monitor = Monitor(Config(data_dir=tmp_path),collect,lambda:now,sleep=one_sample)
    monitor.start_sampler = lambda *_: None
    await monitor.load_registry()
    store = monitor.ssh_grants.store

    async def register():
        async with monitor.settings_lock:
            await monitor.save_settings(host,MachineSettings(),registration=host.model_dump_json())
        return monitor.machines[host.id]

    pending = None
    try:
        registered = await register()
        generation = store.context(host.id)['generation']
        before = (await monitor.observe(registered))['source_observation']
        now += 1_000
        is_delayed = True
        pending = asyncio.create_task(monitor.sample_machine(registered,None))
        if change == 'updated':
            monitor.samplers[host.id] = pending  # A settings-only edit keeps the active sampler.
        await asyncio.wait_for(started.wait(),5)
        if change == 'updated':
            await monitor.configure(host.id,MachineSettings(machine_description='updated during probe'))
            assert monitor.machines[host.id] != registered
        else:
            await monitor.remove(host.id)
            if change == 'reregistered':
                replacement = await register()
                assert replacement == registered and replacement is not registered
                assert store.context(host.id)['generation'] != generation
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(pending,5)
        with monitor.history.connect(read=True) as db:
            assert db.execute('SELECT count(*) FROM host_ticks').fetchone()[0] == 0
        if change == 'updated':
            assert monitor.latest[host.id]['metrics']['cpu_count'] == 8
            assert 'source_observation' not in monitor.latest[host.id]
            assert monitor.source_observations.get(host.id) == before
            assert stored_observation(monitor,host) == before
            assert store.context(host.id)['eligible']
        else:
            assert host.id not in monitor.latest
            assert host.id not in monitor.scopes
            assert host.id not in monitor.source_observations
            assert stored_observation(monitor,host) is None
            if change == 'reregistered':
                assert not store.context(host.id)['eligible']
            else:
                with pytest.raises(GrantError) as ex:
                    store.context(host.id)
                unauthorized(ex,'source_missing')
    finally:
        if pending is not None:
            pending.cancel()
            await asyncio.gather(pending,return_exceptions=True)
        await monitor.close()


async def test_legacy_tick_without_scope_cannot_seed_host_authorization(tmp_path):
    old = Machine(id='old',mode='ssh',ssh_alias='old.invalid',expected_host_id='a'*32)
    verified = Machine(id='verified',mode='ssh',ssh_alias='verified.invalid',expected_host_id='b'*32)
    now = 1_800_000_000_000
    legacy = History(tmp_path,lambda:now)
    legacy.prepare()
    try:
        for node, metrics in ((old,{}),(verified,{'scope':'host'})):
            legacy.append(node.history_key,'fixture',dict(observed_at=now-1_000,received_at=now-1_000,
                          source='ssh',boot=BOOT,status='normal',metrics=metrics))
        with legacy.connect() as db:
            drop_grant_fixture_tables(db)
            db.execute('PRAGMA user_version=16')
    finally:
        legacy.close()

    monitor = Monitor(Config(data_dir=tmp_path,machines=(old,verified)),clock=lambda:now)
    monitor.start_sampler = lambda *_: None
    try:
        await monitor.load_registry()
        store = monitor.ssh_grants.store
        assert set(monitor.machine_roster()) == {old.id,verified.id}
        assert stored_observation(monitor,old) is None
        assert not store.context(old.id)['eligible']
        with pytest.raises(GrantError) as ex:
            store.set_target(old.id,target())
        unauthorized(ex,'target_ineligible')
        assert stored_observation(monitor,verified).scope == 'host'
        assert store.context(verified.id)['eligible']
    finally:
        await monitor.close()


async def test_projection_outage_is_not_an_aba_escape(tmp_path):
    host = Machine(id='host',mode='ssh',ssh_alias='fixture.invalid',expected_host_id='a'*32)
    cfg = Config(data_dir=tmp_path,machines=(host,))
    monitor = Monitor(cfg)
    monitor.start_sampler = lambda *_: None
    await monitor.load_registry()
    await stop_fixture_worker(monitor)
    try:
        grants, now = monitor.ssh_grants, monitor.clock()
        store = grants.store
        await grants.observe(host,SourceObservation(BOOT,'host',None,now))
        store.set_target('host',target())
        person = (await monitor.save_person('Temporary'))['id']
        store.add_key(person,*ed25519(key(1)),'')
        save(store,[person],'host')
        original = store.sync_projection
        def unavailable(*args):
            raise sqlite3.OperationalError('synthetic transient failure')
        store.sync_projection = unavailable
        await grants.observe(host,SourceObservation(BOOT,'container','c'*64,now+1))
        store.sync_projection = original
        await grants.observe(host,SourceObservation(BOOT,'host',None,now+2))
        assert store.begin() == {}
        assert store.context('host')['target']['suspended']
        assert slot(store)['status'] == 'cancelled'
    finally:
        await monitor.close()
