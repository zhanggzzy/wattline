import sqlite3

from fastapi.testclient import TestClient
import pytest

from wattline.app import create_app
from wattline.config import Config, Machine
from wattline.machine_views import SourceObservation
from wattline.service import Monitor

NOW = 1_790_000_000_000
BOOT = '00000000-0000-4000-8000-000000000001'


@pytest.fixture
def fixture(tmp_path):
    config = Config(data_dir=tmp_path, machines=[
        Machine(id=id,mode='ssh',ssh_alias=id+'.invalid',expected_host_id=key*32,enabled=False)
        for id,key in [('first','a'),('second','b'),('linked','c')]])
    monitor = Monitor(config, clock=lambda: NOW)
    with TestClient(create_app(config,monitor=monitor), base_url='http://localhost') as client:
        yield client,monitor


def machines(client):
    return {row['id']:row for row in client.get('/api/snapshot').json()['machines']}


def person(client,name):
    return client.post('/api/people',json={'name':name}).json()['id']


def patch(snapshot,id,**fields):
    return {'id':id,'expected_resource_revision':snapshot[id]['resource_revision'],**fields}


def batch(client,*edits):
    return client.post('/api/allocations/batch',json={'edits':edits})


def task(client,owner,**fields):
    res = client.post('/api/tasks',json={'title':'A task note','note':'Synthetic note','owner_person_id':owner,**fields})
    assert res.status_code == 201, res.text
    return res.json()


def test_task_reference_links_do_not_touch_assignments_or_spans(fixture):
    client, monitor = fixture
    operator = person(client,'Synthetic assignee')
    contact = person(client,'Synthetic contact')
    assert client.put('/api/machines/first/assignees',json={'person_ids':[operator]}).status_code == 200
    note = task(client,contact)
    assert client.put('/api/tasks/'+note['id'],json={'title':'Changed title','owner_person_id':contact}).status_code == 200

    def spans():
        with monitor.history.connect(read=True) as db:
            return db.execute('SELECT * FROM resource_assignment_spans').fetchall()

    prior = spans()
    start = machines(client)
    result = batch(client,patch(start,'first',task_ids=[note['id']]))
    assert result.status_code == 200
    record, = result.json()['resources']
    assert record['task_ids'] == [note['id']] and record['person_ids'] == [operator]
    assert record['resource_revision'] != start['first']['resource_revision']
    assert spans() == prior
    with monitor.history.connect(read=True) as db:
        assert db.execute('SELECT field FROM resource_change_log ORDER BY id DESC LIMIT 1').fetchone() == ('tasks',)
    assert client.delete(f'/api/people/{contact}',headers={'content-type':'application/json'}).status_code == 204
    assert client.get('/api/tasks').json()[0]['owner_person_id'] is None
    assert batch(client,patch(machines(client),'first',task_ids=[])).status_code == 200
    assert machines(client)['first']['task_ids'] == []
    assert spans() == prior
    assert client.request('DELETE','/api/tasks/'+note['id'],json={'confirm':True}).status_code == 204
    assert client.get('/api/tasks').json() == []
    assert batch(client,patch(machines(client),'first',task_ids=[note['id']])).json()['detail']['code'] == 'task_missing'


def test_unrelated_edit_same_resource_and_aba_are_distinguished(fixture):
    client, monitor = fixture
    person_id = person(client,'Synthetic assignee')
    initial = machines(client)
    client.put('/api/machines/second/assignees',json={'person_ids':[person_id]}).raise_for_status()
    assert batch(client,patch(initial,'first',person_ids=[person_id])).status_code == 200
    latest = machines(client)
    assert batch(client,patch(initial,'first',person_ids=[])).json()['detail']['items'][0]['is_aba'] is False
    client.put('/api/machines/first/assignees',json={'person_ids':[]}).raise_for_status()
    client.put('/api/machines/first/assignees',json={'person_ids':[person_id]}).raise_for_status()
    conflict = batch(client,patch(latest,'second',person_ids=[]),patch(latest,'first',person_ids=[]))
    assert conflict.status_code == 409
    info, = conflict.json()['detail']['items']
    assert info['is_aba'] is True
    assert info['overlapping_fields'] == info['changed_fields'] == ['assignees']
    assert machines(client)['second']['assigned_users'][0]['id'] == person_id
    current = machines(client)
    failed = batch(client,patch(current,'first',person_ids=[]),patch(current,'second',room_id='nonexistent'))
    assert failed.status_code == 409 and failed.json()['detail']['code'] == 'room_missing'
    assert machines(client)['first']['assigned_users'][0]['id'] == person_id
    # The invalid second edit also rolls back audit/span changes from the first.
    assert machines(client)['first']['resource_revision'] == current['first']['resource_revision']


def test_room_and_cluster_removal_reach_all_verified_linked_sources(fixture):
    client, monitor = fixture
    r1 = client.post('/api/rooms',json={'name':'Room A'}).json()['id']
    r2 = client.post('/api/rooms',json={'name':'Room B'}).json()['id']
    client.put('/api/resources/first/room',json={'room_id':r1}).raise_for_status()
    client.put('/api/resources/linked/room',json={'room_id':r2}).raise_for_status()
    cid = client.post('/api/clusters',json={'name':'Across','members':['first','linked']}).json()['id']
    monitor.source_observations.update(first=SourceObservation(BOOT,'host',None,NOW),
                                       linked=SourceObservation(BOOT,'container','c'*64,NOW))
    before = machines(client)
    assert set(before) == {'first','second'} and before['first']['cluster_ids'] == [cid]
    client.put('/api/machines/first/settings',json={'enabled':False,'checks':['cpu'],'room_id':None}).raise_for_status()
    assert machines(client)['first']['room_id'] is None
    with monitor.history.connect(read=True) as db:
        assert db.execute('SELECT * FROM resource_rooms').fetchall() == []
    client.put('/api/clusters/'+cid,json={'name':'Across','members':[]}).raise_for_status()
    assert machines(client)['first']['cluster_ids'] == []
    assert batch(client,patch(machines(client),'first',room_id=r2,cluster_ids=[cid])).status_code == 200
    assert batch(client,patch(machines(client),'first',room_id=None,cluster_ids=[])).status_code == 200
    with monitor.history.connect(read=True) as db:
        assert db.execute('SELECT * FROM cluster_resources').fetchall() == []
        assert db.execute('SELECT * FROM resource_rooms').fetchall() == []


def test_required_m3_structure_is_checked(fixture):
    client,monitor = fixture
    with monitor.history.connect() as db:
        db.execute('DROP TABLE resource_tasks')
    with pytest.raises(sqlite3.DatabaseError,match='resource_tasks'):
        monitor.history.prepare()
