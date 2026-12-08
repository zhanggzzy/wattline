import sqlite3
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
import pytest

from wattline.app import create_app
from wattline.config import Config, Machine
from wattline.resources import update_alerts
from wattline.schedule import window
from wattline.service import Monitor

NOW = 1_790_000_000_000


def test_schedule_observed_anomalies_do_not_split_assignments(tmp_path):
    clock = [NOW]
    config = Config(data_dir=tmp_path, archive_timezone='Asia/Shanghai', machines=[
        Machine(id='fixture', name='Compute Fixture', mode='ssh', ssh_alias='fixture.invalid',
                expected_host_id='a'*32, enabled=False)])
    monitor = Monitor(config,clock=lambda:clock[0])
    with TestClient(create_app(config,monitor=monitor),base_url='http://localhost') as client:
        def route(start=NOW-3000,end=NOW+100000,**filters):
            response = client.get('/api/schedule/machines',params={'from':start,'to':end,**filters})
            assert response.status_code == 200, response.text
            return response.json()

        def create(name):
            return client.post('/api/people',json={'name':name}).json()['id']

        alice, bob = create('First  Person'),create('Second Person')
        path = '/api/machines/fixture/assignees'
        clock[0] += 5000
        assert client.put(path,json={'person_ids':[alice]}).status_code == 200
        clock[0] += 5000
        assert client.put(path,json={'person_ids':[alice,bob]}).status_code == 200
        with monitor.history.connect() as db:
            update_alerts(db,'fixture','gpu','Compute Fixture',clock[0]+2000,
                          {'collection':('critical','Synthetic offline')},{},None)
        clock[0] += 10000
        schedule = route()
        assert schedule['tracking_enabled_at'] == NOW and schedule['archive_timezone'] == 'Asia/Shanghai'
        row, = schedule['machines']
        assert [item['from'] for item in row['spans']] == [NOW+5000,NOW+10000]
        assert [item['to'] for item in row['spans']] == [NOW+20000,NOW+20000]
        assert row['anomalies'][0]['from'] == NOW+12000 and row['active_alert_id']
        assert not route(NOW-10000,NOW-1)['machines'][0]['spans']
        assert route(person_id=alice,only_anomaly='true')['machines'][0]['id'] == 'fixture'
        assert not route(q='something else')['machines']
        assert not route(person_id=999)['machines']
        assert client.put(f'/api/people/{alice}',json={'name':'Updated  First'}).status_code == 200
        assert client.put(path,json={'person_ids':[bob]}).status_code == 200
        assert client.delete(f'/api/people/{alice}',headers={'content-type':'application/json'}).status_code == 204
        clock[0] += 1
        stored = route()['machines'][0]['spans']
        assert stored[0]['person_id'] is None and stored[0]['person_name_snapshot'] == 'Updated  First'
        assert stored[0]['ended_at'] == NOW+20000
        assert stored[1]['from'] == NOW+10000 and stored[1]['ended_at'] is None
        assert client.get('/api/schedule/machines',params={'from':NOW,'to':NOW}).status_code == 422
        assert client.get('/api/schedule/machines',params={'from':NOW}).status_code == 422


def test_dst_day_columns_use_archive_timezone():
    from datetime import date
    result = window(ZoneInfo('America/New_York'),NOW,'week',None,None,date(2026,3,7),date(2026,3,9),0)
    assert [(end-start)//3_600_000 for start,end in zip(result,result[1:])] == [24,23,24]


def test_missing_assignment_baseline_fails_fast(tmp_path):
    config = Config(data_dir=tmp_path)
    monitor = Monitor(config)
    monitor.history.prepare()
    with monitor.history.connect() as db:
        db.execute('DELETE FROM assignment_history_meta')
    monitor.history.close()
    with pytest.raises(sqlite3.DatabaseError,match='baseline missing'), TestClient(create_app(config)):
        pytest.fail('Opened without an assignment-history baseline')
