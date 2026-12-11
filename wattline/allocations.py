"""Atomic optimistic allocation edits and advisory task notes."""
import hashlib
import json
import uuid

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from .assignment_history import (
    apply_resource_assignees, apply_resource_clusters, apply_resource_room,
    assignment_state, cluster_state, record_change, room_state,
)
from .config import MachineId, PersonId, normalize_person_name


TASK_SCHEMA = (
    """CREATE TABLE work_tasks (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, note TEXT,
        owner_person_id INTEGER REFERENCES people(id) ON DELETE SET NULL, created_at INTEGER NOT NULL
    ) WITHOUT ROWID""",
    """CREATE TABLE resource_tasks (
        resource_kind TEXT NOT NULL, resource_key TEXT NOT NULL,
        task_id TEXT NOT NULL REFERENCES work_tasks(id) ON DELETE CASCADE,
        PRIMARY KEY(resource_kind,resource_key,task_id)
    ) WITHOUT ROWID""",
    'CREATE INDEX resource_tasks_task ON resource_tasks(task_id)',
)

PATCH_FIELDS = {'room_id':'room', 'cluster_ids':'clusters', 'person_ids':'assignees',
                'shared':'assignees', 'task_ids':'tasks'}


class TaskNote(BaseModel):
    model_config = ConfigDict(extra='forbid')
    title: str = Field(min_length=1,max_length=60)
    note: str | None = Field(default=None,max_length=120)
    owner_person_id: PersonId | None = None

    @model_validator(mode='after')
    def normalize(self):
        self.title = normalize_person_name(self.title)
        self.note = normalize_person_name(self.note) if self.note is not None else None
        if not self.title:
            raise ValueError('task_title_required')
        return self


class ResourceEdit(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: MachineId
    expected_resource_revision: str = Field(pattern=r'^r[0-9]{1,19}:[a-f0-9]{12}$')
    room_id: MachineId | None = None
    cluster_ids: tuple[MachineId,...] = Field(default=(),max_length=256)
    person_ids: tuple[PersonId,...] = Field(default=(),max_length=256)
    shared: StrictBool = False
    task_ids: tuple[MachineId,...] = Field(default=(),max_length=256)

    @model_validator(mode='after')
    def valid_fields(self):
        if not self.model_fields_set & PATCH_FIELDS.keys():
            raise ValueError('allocation_empty_edit')
        for field in ('cluster_ids','person_ids','task_ids'):
            ids = getattr(self,field)
            if len(ids) != len(set(ids)):
                raise ValueError('allocation_duplicate_id')
        if self.shared and self.person_ids:
            raise ValueError('invalid_assignees')
        return self


class AllocationBatch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    edits: tuple[ResourceEdit,...] = Field(min_length=1,max_length=256)

    @model_validator(mode='after')
    def unique_targets(self):
        if len({edit.id for edit in self.edits}) != len(self.edits):
            raise ValueError('allocation_duplicate_resource')
        return self


class AllocationConflict(Exception):
    def __init__(self, items):
        self.items = items


class AllocationReference(Exception):
    def __init__(self, code, resource):
        self.code = code
        self.resource = resource


def task_ids(db,key):
    return [id for (id,) in db.execute('SELECT task_id FROM resource_tasks WHERE resource_kind=? AND resource_key=? ORDER BY task_id',
                                      key.split(':',1))]


def apply_resource_tasks(db,key,ids,at,*,via='form',batch=None):
    kind,raw = key.split(':',1)
    before,after = task_ids(db,key),sorted(ids)
    if before == after:
        return
    db.executemany('DELETE FROM resource_tasks WHERE resource_kind=? AND resource_key=? AND task_id=?',
                   ((kind,raw,id) for id in sorted(set(before)-set(after))))
    db.executemany('INSERT INTO resource_tasks VALUES (?,?,?)',
                   ((kind,raw,id) for id in sorted(set(after)-set(before))))
    record_change(db,key,at,'tasks',before,after,via,batch)


def source_state(db,key):
    return {'room_id':room_state(db,key), 'cluster_ids':cluster_state(db,key),
            **assignment_state(db,key.split(':',1)[1]), 'task_ids':task_ids(db,key)}


def allocation_state(db, id, keys):
    sources = [(key,source_state(db,key)) for key in keys]
    primary = sources[0][1]
    public = dict(primary)
    public['room_id'] = next((item['room_id'] for _,item in sources if item['room_id'] is not None),None)
    for field in ('cluster_ids','task_ids'):
        public[field] = sorted({entry for _,item in sources for entry in item[field]})
    placeholders = ','.join('?' for _ in keys)
    latest = db.execute(f'SELECT max(id) FROM resource_change_log WHERE resource IN ({placeholders})',keys).fetchone()[0] or 0
    digest = hashlib.sha256(json.dumps(sources, sort_keys=True, separators=(',',':')).encode()).hexdigest()[:12]
    return dict(public,id=id,resource_revision=f'r{latest}:{digest}'),sources


def read_allocation(history, targets, include_task_labels=False):
    with history.connect(read=True) as db:
        records = {id:allocation_state(db,id,keys)[0] for id,keys in targets.items()}
        if include_task_labels and any(record['task_ids'] for record in records.values()):
            titles = dict(db.execute('SELECT id,title FROM work_tasks'))
            for record in records.values():
                record['task_labels'] = [titles[id] for id in record['task_ids'] if id in titles]
        return records


def _exists(db, table, ids):
    if not ids:
        return True
    slots = ','.join('?' for _ in ids)
    return db.execute(f'SELECT count(*) FROM {table} WHERE id IN ({slots})',tuple(ids)).fetchone()[0] == len(ids)


def save_batch(history, targets, edits, at, provision=None):
    with history.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        conflicts, ready = [], []
        batch = uuid.uuid4().hex
        for edit in edits:
            keys = targets.get(edit.id)
            if not keys:
                raise AllocationReference('resource_missing',edit.id)
            fields = edit.model_fields_set & PATCH_FIELDS.keys()
            current, sources = allocation_state(db,edit.id,keys)
            token = current['resource_revision']
            if token != edit.expected_resource_revision:
                prior, prior_hash = edit.expected_resource_revision[1:].split(':')
                ids_sql = ','.join('?' for _ in keys)
                changed = {row[0] for row in db.execute(
                    f'SELECT DISTINCT field FROM resource_change_log WHERE resource IN ({ids_sql}) AND id>?',
                    (*keys,min(int(prior),2**63-1)))}
                if not changed:
                    changed.add('projection')
                conflicts.append({'id':edit.id,'status':'conflict','changed_fields':sorted(changed),
                                  'overlapping_fields':sorted(changed & {PATCH_FIELDS[f] for f in fields}),
                                  'is_aba':token.endswith(':'+prior_hash),'current':current})
            ready.append((edit,keys,fields,current,sources))
        if conflicts:
            raise AllocationConflict(conflicts)
        grants = {}
        for edit,keys,fields,current,sources in ready:
            people, shared = edit.person_ids, edit.shared
            if 'shared' not in fields:
                shared = current['shared'] if 'person_ids' not in fields else False
            if 'person_ids' not in fields:
                people = () if shared else tuple(current['person_ids'])
            for table, refs, code in (
                ('rooms',[edit.room_id] if 'room_id' in fields and edit.room_id is not None else [],'room_missing'),
                ('clusters', edit.cluster_ids,'cluster_missing'),
                ('people', people if fields & {'person_ids','shared'} else (),'person_missing'),
                ('work_tasks', edit.task_ids,'task_missing'),
            ):
                if not _exists(db,table,refs):
                    raise AllocationReference(code,edit.id)
            scope = {'via':'canvas','batch':batch}
            if fields & {'person_ids','shared'}:
                changed = apply_resource_assignees(db,keys[0],people,shared,at,**scope)
                if changed and provision and keys[0].startswith('compute:'):
                    grants[edit.id] = provision(db, edit.id, keys[0].split(':',1)[1],
                                               current['person_ids'], () if shared else people)
            for index,(key,source) in enumerate(sources):
                if 'room_id' in fields:
                    apply_resource_room(db,key,edit.room_id,at,**scope)
                if 'cluster_ids' in fields:
                    selected = set(edit.cluster_ids) if index == 0 else set(source['cluster_ids']) & set(edit.cluster_ids)
                    apply_resource_clusters(db,key,selected,at,**scope)
                if 'task_ids' in fields:
                    selected = set(edit.task_ids) if index == 0 else set(source['task_ids']) & set(edit.task_ids)
                    apply_resource_tasks(db,key,selected,at,**scope)
        result = [allocation_state(db,edit.id,targets[edit.id]) for edit in edits]
        for record, _ in result:
            grant = grants.get(record['id'])
            if grant:
                record['ssh_provisioning'] = grant
        return result


def task_view(db,id):
    row = db.execute('SELECT id,title,note,owner_person_id,created_at FROM work_tasks WHERE id=?',(id,)).fetchone()
    if row is None:
        raise AllocationReference('task_missing',id)
    return dict(zip(('id','title','note','owner_person_id','created_at'),row))


def read_tasks(history):
    with history.connect(read=True) as db:
        return [task_view(db,id) for id, in db.execute('SELECT id FROM work_tasks ORDER BY title,id')]


def save_task(history, id, note, at):
    with history.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if note.owner_person_id is not None and not _exists(db,'people',[note.owner_person_id]):
            raise AllocationReference('person_missing',id)
        if id is None:
            id = uuid.uuid4().hex
            db.execute('INSERT INTO work_tasks VALUES (?,?,?,?,?)',(id,note.title,note.note,note.owner_person_id,at))
        else:
            task_view(db,id)
            db.execute('UPDATE work_tasks SET title=?,note=?,owner_person_id=? WHERE id=?',
                       (note.title,note.note,note.owner_person_id,id))
        return task_view(db,id)


def delete_task(history,id,at):
    with history.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        task_view(db,id)
        keys = db.execute('SELECT resource_kind,resource_key FROM resource_tasks WHERE task_id=?',(id,)).fetchall()
        for kind,raw in keys:
            key = kind+':'+raw
            apply_resource_tasks(db,key,set(task_ids(db,key))-{id},at)
        db.execute('DELETE FROM work_tasks WHERE id=?',(id,))
