"""Transactional usage history and resource relationship commands."""
import json
import time

from .groups import ResourceLocation, write_room_link
from .resources import write_resource_users


HISTORY_SCHEMA = (
    """CREATE TABLE assignment_history_meta (
           id INTEGER PRIMARY KEY CHECK(id=1), tracking_enabled_at INTEGER NOT NULL)""",
    """CREATE TABLE resource_assignment_spans (
           id INTEGER PRIMARY KEY, resource_kind TEXT NOT NULL, resource_key TEXT NOT NULL,
           entry_kind TEXT NOT NULL CHECK(entry_kind IN ('person','shared')),
           person_id INTEGER REFERENCES people(id) ON DELETE SET NULL, person_name_snapshot TEXT,
           started_at INTEGER, start_known INTEGER NOT NULL CHECK(start_known IN (0,1)),
           observed_baseline_at INTEGER, ended_at INTEGER, end_reason TEXT, source_via TEXT NOT NULL,
           actor_login TEXT, batch_id TEXT,
           CHECK((start_known=1 AND started_at IS NOT NULL AND observed_baseline_at IS NULL)
              OR (start_known=0 AND started_at IS NULL AND observed_baseline_at IS NOT NULL)),
           CHECK(ended_at IS NULL OR ended_at >= coalesce(started_at,observed_baseline_at)))""",
    """CREATE UNIQUE INDEX assignment_open_person ON resource_assignment_spans(resource_kind,resource_key,person_id)
           WHERE ended_at IS NULL AND entry_kind='person'""",
    """CREATE UNIQUE INDEX assignment_open_shared ON resource_assignment_spans(resource_kind,resource_key)
           WHERE ended_at IS NULL AND entry_kind='shared'""",
    """CREATE INDEX assignment_resource_window ON resource_assignment_spans(resource_kind,resource_key,ended_at)""",
    """CREATE TABLE resource_change_log (
           id INTEGER PRIMARY KEY AUTOINCREMENT, resource TEXT NOT NULL, at INTEGER NOT NULL, field TEXT NOT NULL,
           before_json TEXT, after_json TEXT, source_via TEXT NOT NULL, actor_login TEXT, batch_id TEXT)""",
    """CREATE INDEX resource_change_revision ON resource_change_log(resource,id)""",
)


def now_ms():
    return time.time_ns() // 1_000_000


def migrate_history(db, at):
    for statement in HISTORY_SCHEMA:
        db.execute(statement)
    db.execute('INSERT INTO assignment_history_meta VALUES (1,?)', (at,))
    db.execute("""INSERT INTO resource_assignment_spans
        (resource_kind,resource_key,entry_kind,person_id,person_name_snapshot,start_known,observed_baseline_at,source_via)
        SELECT CASE WHEN m.machine IN (SELECT id FROM storage_resources) THEN 'storage' ELSE 'compute' END,
               m.machine,'person',p.id,p.name,0,?,'migration'
        FROM machine_assignees m JOIN people p ON p.id=m.person""", (at,))
    db.execute("""INSERT INTO resource_assignment_spans
        (resource_kind,resource_key,entry_kind,start_known,observed_baseline_at,source_via)
        SELECT CASE WHEN resource IN (SELECT id FROM storage_resources) THEN 'storage' ELSE 'compute' END,
               resource,'shared',0,?,'migration'
        FROM shared_users""", (at,))


def record_change(db, key, at, field, before, after, via='form', batch=None):
    if before != after:
        db.execute("""INSERT INTO resource_change_log
            (resource,at,field,before_json,after_json,source_via,batch_id) VALUES (?,?,?,?,?,?,?)""",
                   (key, at, field, json.dumps(before, ensure_ascii=False),
                    json.dumps(after, ensure_ascii=False), via, batch))


def assignment_state(db, raw):
    return {'person_ids':[person for (person,) in db.execute(
                'SELECT person FROM machine_assignees WHERE machine=? ORDER BY person', (raw,))],
            'shared':bool(db.execute('SELECT 1 FROM shared_users WHERE resource=?',(raw,)).fetchone())}


def apply_resource_assignees(db, key, people, shared, at, *, via='form', batch=None, reason='changed'):
    kind, raw = key.split(':', 1)
    previous = assignment_state(db, raw)
    proposed = {'person_ids':sorted(people), 'shared':shared}
    if proposed == previous:
        return False
    enabled = db.execute('SELECT tracking_enabled_at FROM assignment_history_meta WHERE id=1').fetchone()[0]
    last = db.execute("""SELECT max(max(coalesce(started_at,observed_baseline_at),
                                        coalesce(ended_at,0))) FROM resource_assignment_spans
                         WHERE resource_kind=? AND resource_key=?""", (kind,raw)).fetchone()[0]
    at = max(enabled, at, last or 0)
    active = {(entry,person): span for span,entry,person in db.execute(
        """SELECT id,entry_kind,person_id FROM resource_assignment_spans
           WHERE resource_kind=? AND resource_key=? AND ended_at IS NULL""", (kind,raw))}
    wanted = {('shared',None)} if shared else {('person',person) for person in people}
    write_resource_users(db, raw, people, shared)
    for token, span in active.items():
        if token not in wanted:
            db.execute('UPDATE resource_assignment_spans SET ended_at=?,end_reason=? WHERE id=?',
                       (at,reason,span))
    for entry,person in sorted(wanted - active.keys()):
        name = db.execute('SELECT name FROM people WHERE id=?', (person,)).fetchone()[0] if person else None
        db.execute("""INSERT INTO resource_assignment_spans
            (resource_kind,resource_key,entry_kind,person_id,person_name_snapshot,started_at,start_known,source_via,batch_id)
            VALUES (?,?,?,?,?,?,1,?,?)""", (kind,raw,entry,person,name,at,via,batch))
    record_change(db,key,at,'assignees',previous,proposed,via,batch)
    return True


def room_state(db, key):
    row = db.execute('SELECT room FROM resource_rooms WHERE resource=?', (key,)).fetchone()
    return row[0] if row else None


def apply_resource_room(db, key, room, at, *, via='form', batch=None):
    before = room_state(db,key)
    if before != room:
        write_room_link(db,key,ResourceLocation(room_id=room))
        record_change(db,key,at,'room',before,room,via,batch)


def cluster_state(db, key):
    return [id for (id,) in db.execute('SELECT cluster FROM cluster_resources WHERE resource=? ORDER BY cluster', (key,))]


def apply_resource_clusters(db, key, clusters, at, *, via='form', batch=None):
    before = cluster_state(db,key)
    after = sorted(clusters)
    db.executemany('DELETE FROM cluster_resources WHERE cluster=? AND resource=?',
                   ((id,key) for id in sorted(set(before)-set(after))))
    db.executemany('INSERT INTO cluster_resources VALUES (?,?)',
                   ((id,key) for id in sorted(set(after)-set(before))))
    record_change(db,key,at,'clusters',before,after,via,batch)


def refresh_person_history(db, person, at, *, name=None):
    rows = db.execute("""SELECT DISTINCT resource_kind || ':' || resource_key, person_name_snapshot
                         FROM resource_assignment_spans WHERE person_id=? AND ended_at IS NULL""", (person,))
    for key,before in rows:
        record_change(db,key,at,'person_name',before,name)
    if name is not None:
        db.execute('UPDATE resource_assignment_spans SET person_name_snapshot=? WHERE person_id=?', (name,person))
