import json
import sqlite3

from .allocations import TASK_SCHEMA
from .assignment_history import migrate_history, now_ms
from .config import normalize_person_name
from .feishu_store import FEISHU_SCHEMA
from .groups import GROUP_SCHEMA
from .resources import RESOURCE_SCHEMA


from .ssh_grant_schema import GRANT_INDEXES, GRANT_REQUEST_INDEX, GRANT_SCHEMA, GRANT_TABLES


SCHEMA_VERSION = 19
LAST_PRE_GRANT_SCHEMA = 16
GPU_DESCRIPTOR_FIELDS = ('index','name','bus_id','memory_total_mib')
GPU_SAMPLE_FIELDS = ('utilization_percent','memory_used_mib','temperature_c','power_w',
                     'power_kind','power_limit_w','state','process_visibility')

HOT_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS host_ticks (
           machine TEXT NOT NULL, at INTEGER NOT NULL, received_at INTEGER NOT NULL,
           source_at INTEGER, source TEXT NOT NULL, boot TEXT, epoch TEXT NOT NULL,
           status TEXT NOT NULL, metrics TEXT NOT NULL, PRIMARY KEY(machine, at))""",
    'CREATE INDEX IF NOT EXISTS host_ticks_at ON host_ticks(at)',
    """CREATE TABLE IF NOT EXISTS gpu_ticks (
           machine TEXT NOT NULL, at INTEGER NOT NULL, uuid TEXT NOT NULL, metrics TEXT NOT NULL,
           PRIMARY KEY(machine, at, uuid),
           FOREIGN KEY(machine, at) REFERENCES host_ticks(machine, at) ON DELETE CASCADE)""",
    'CREATE INDEX IF NOT EXISTS gpu_ticks_device ON gpu_ticks(machine, uuid, at)',
)

ARCHIVE_SCHEMA = (
    'CREATE TABLE history_machines (id INTEGER PRIMARY KEY, identity TEXT NOT NULL UNIQUE)',
    """CREATE TABLE history_devices (
           id INTEGER PRIMARY KEY, machine INTEGER NOT NULL REFERENCES history_machines(id), uuid TEXT NOT NULL,
           UNIQUE(machine, uuid))""",
    'CREATE TABLE gpu_descriptors (id INTEGER PRIMARY KEY, details TEXT NOT NULL UNIQUE)',
    'CREATE TABLE gpu_generations (id INTEGER PRIMARY KEY, signature TEXT NOT NULL UNIQUE)',
    """CREATE TABLE warm_host_ticks (
           machine INTEGER NOT NULL REFERENCES history_machines(id), at INTEGER NOT NULL, received_at INTEGER NOT NULL,
           source_at INTEGER, source TEXT NOT NULL, boot TEXT, epoch TEXT NOT NULL, status TEXT NOT NULL,
           generation INTEGER REFERENCES gpu_generations(id), metrics TEXT NOT NULL,
           PRIMARY KEY(machine, at)) WITHOUT ROWID""",
    'CREATE INDEX warm_host_ticks_at ON warm_host_ticks(at)',
    """CREATE TABLE warm_gpu_ticks (
           machine INTEGER NOT NULL, at INTEGER NOT NULL, device INTEGER NOT NULL REFERENCES history_devices(id),
           descriptor INTEGER NOT NULL REFERENCES gpu_descriptors(id),
           utilization_percent REAL, memory_used_mib REAL, temperature_c REAL, power_w REAL,
           power_kind TEXT, power_limit_w REAL, state TEXT, process_visibility TEXT,
           PRIMARY KEY(machine, at, device),
           FOREIGN KEY(machine, at) REFERENCES warm_host_ticks(machine, at) ON DELETE CASCADE) WITHOUT ROWID""",
    """CREATE TABLE history_maintenance (
           id INTEGER PRIMARY KEY CHECK(id=1), completed_at INTEGER, running_at INTEGER)""",
    'INSERT INTO history_maintenance(id) VALUES (1)',
    """CREATE TABLE cold_archives (
           cutoff INTEGER PRIMARY KEY, filename TEXT NOT NULL UNIQUE,
           host_count INTEGER NOT NULL, gpu_count INTEGER NOT NULL, file_bytes INTEGER NOT NULL)""",
)


V13_TABLES = frozenset('''
    alerts cluster_resources clusters cold_archives global_configuration gpu_descriptors
    gpu_generations gpu_ticks history_devices history_machines history_maintenance host_ticks
    machine_aliases machine_assignees machine_observations machine_order machine_settings
    machine_ssh_pins pending_machine_removals people removed_config_machines resource_order
    resource_rooms rooms shared_users storage_resources storage_ticks warm_gpu_ticks warm_host_ticks
'''.split())
V13_INDEXES = frozenset('''
    active_resource_alert alerts_last_at cluster_resources_resource gpu_ticks_device host_ticks_at
    machine_assignees_person resource_rooms_room storage_ticks_at warm_host_ticks_at
'''.split())


class IncompatibleSchema(sqlite3.DatabaseError):
    """This database cannot be opened by this binary."""


def verify_schema_invariants(db, version):
    objects = set(db.execute("SELECT type,name FROM sqlite_master WHERE type IN ('table','index')"))
    if objects & {('table','machine_claims'), ('table','machine_claim_audit')}:
        raise IncompatibleSchema('Retired AN-310 candidate schema. Restore the pre-upgrade v13 backup.')
    if version < 13:
        return
    tables, indexes = set(V13_TABLES), set(V13_INDEXES)
    if version >= 14:
        tables.update(('feishu_channel','feishu_delivery','feishu_seen'))
        indexes.update(('feishu_delivery_due','feishu_seen_expiry'))
    if version >= 15:
        tables.update(('assignment_history_meta','resource_assignment_spans','resource_change_log'))
        indexes.update(('assignment_open_person','assignment_open_shared','assignment_resource_window','resource_change_revision'))
    if version >= 16:
        tables.update(('work_tasks','resource_tasks'))
        indexes.add('resource_tasks_task')
    if version >= 18:
        tables.update(GRANT_TABLES)
        indexes.update(GRANT_INDEXES)
        if version == 18:
            tables.add('ssh_grant_previews')
        else:
            indexes.add('ssh_grant_job_request')
    required = {('table', name) for name in tables} | {('index', name) for name in indexes}
    missing = required - objects
    if missing:
        raise IncompatibleSchema('Incomplete Wattline schema: ' + ', '.join(name for _,name in sorted(missing)))
    milestones = {
        14: {'feishu_channel':('id','destination','enabled_at'),
             'feishu_delivery':('alert','phase','label','observed_at','attempts','next_at','sent_at'),
             'feishu_seen':('digest','expires_at')},
        15: {'assignment_history_meta':('id','tracking_enabled_at'),
             'resource_assignment_spans':('id','resource_kind','resource_key','entry_kind','person_id',
               'person_name_snapshot','started_at','start_known','observed_baseline_at','ended_at',
               'end_reason','source_via','actor_login','batch_id'),
             'resource_change_log':('id','resource','at','field','before_json','after_json','source_via','actor_login','batch_id')},
        16: {'work_tasks':('id','title','note','owner_person_id','created_at'),
             'resource_tasks':('resource_kind','resource_key','task_id')},
        18: {'ssh_grant_targets':('generation','host','port','account','host_key','host_fp',
                                  'verified','suspended','version')},
    }
    for milestone, columns in milestones.items():
        if version < milestone:
            continue
        for table, expected in columns.items():
            actual = tuple(row[1] for row in db.execute(f'PRAGMA table_info({table})'))
            if actual != expected:
                raise IncompatibleSchema(f'Unexpected Wattline table structure: {table}')
    if version >= 15 and not db.execute(
        'SELECT 1 FROM assignment_history_meta WHERE id=1 AND tracking_enabled_at>=0'
    ).fetchone():
        raise IncompatibleSchema('Incomplete Wattline schema: assignment history baseline missing')
    if 'ssh_poll_reuse' not in {column[1] for column in db.execute('PRAGMA table_info(global_configuration)')}:
        raise IncompatibleSchema('Incomplete Wattline schema: global_configuration.ssh_poll_reuse')


def prepare_schema(db, clock=now_ms):
    db.execute('BEGIN IMMEDIATE')
    version = db.execute('PRAGMA user_version').fetchone()[0]
    verify_schema_invariants(db, version)
    if version == SCHEMA_VERSION:
        return
    if version == 18:
        db.execute('DROP TABLE ssh_grant_previews')
        db.execute(GRANT_REQUEST_INDEX)
        verify_schema_invariants(db, SCHEMA_VERSION)
        db.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
        return
    if version != 0 and not 2 <= version <= LAST_PRE_GRANT_SCHEMA:
        raise IncompatibleSchema('监控历史库版本不受支持')
    if version == 0:
        tables = {name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables and tables != {'host_ticks', 'gpu_ticks'}:
            raise IncompatibleSchema('监控历史库结构无法识别')
        for statement in (*HOT_SCHEMA, *ARCHIVE_SCHEMA):
            db.execute(statement)
    if version < 3:
        db.execute('CREATE TABLE machine_aliases (machine TEXT PRIMARY KEY, alias TEXT NOT NULL) WITHOUT ROWID')
    if version < 4:
        db.execute("""CREATE TABLE machine_settings (
            machine TEXT PRIMARY KEY, registration TEXT, settings TEXT NOT NULL) WITHOUT ROWID""")
    if version < 5:
        db.execute("""CREATE TABLE machine_ssh_pins (
            machine TEXT PRIMARY KEY, fingerprint TEXT NOT NULL) WITHOUT ROWID""")
    if version < 6:
        db.execute("""CREATE TABLE machine_order (
            machine TEXT PRIMARY KEY, position INTEGER NOT NULL UNIQUE) WITHOUT ROWID""")
    if version < 7:
        db.execute('CREATE TABLE removed_config_machines (machine TEXT PRIMARY KEY) WITHOUT ROWID')
        db.execute('CREATE TABLE pending_machine_removals (machine TEXT PRIMARY KEY) WITHOUT ROWID')
    if version < 8:
        migrate_assignees(db)
    if version < 9:
        for statement in RESOURCE_SCHEMA:
            db.execute(statement)
    if version < 10:
        for statement in GROUP_SCHEMA:
            db.execute(statement)
    if version < 11:
        db.execute('ALTER TABLE rooms ADD COLUMN idle_memory_tolerance_mib REAL')
        db.execute('ALTER TABLE clusters ADD COLUMN idle_memory_tolerance_mib REAL')
        db.execute("""CREATE TABLE global_configuration (
            id INTEGER PRIMARY KEY CHECK(id=1), idle_memory_tolerance_mib REAL)""")
        db.execute('INSERT INTO global_configuration(id) VALUES (1)')
    if version < 12:
        db.execute("""CREATE TABLE machine_observations (
            machine TEXT PRIMARY KEY, boot TEXT, scope TEXT NOT NULL, container_id TEXT,
            at INTEGER NOT NULL) WITHOUT ROWID""")
    if version < 13:
        db.execute("""ALTER TABLE global_configuration ADD COLUMN ssh_poll_reuse INTEGER
                      CHECK(ssh_poll_reuse IN (0, 1))""")
    if version < 14:
        for statement in FEISHU_SCHEMA:
            db.execute(statement)
    if version < 15:
        migrate_history(db, clock())
    if version < 16:
        for statement in TASK_SCHEMA:
            db.execute(statement)
    for statement in GRANT_SCHEMA:
        db.execute(statement)
    verify_schema_invariants(db, SCHEMA_VERSION)
    db.execute(f'PRAGMA user_version={SCHEMA_VERSION}')


def migrate_assignees(db):
    db.execute('CREATE TABLE people (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE)')
    db.execute("""CREATE TABLE machine_assignees (
        machine TEXT NOT NULL, person INTEGER NOT NULL REFERENCES people(id) ON DELETE RESTRICT,
        PRIMARY KEY(machine, person)) WITHOUT ROWID""")
    db.execute('CREATE INDEX machine_assignees_person ON machine_assignees(person)')
    names = {}
    rows = db.execute('SELECT machine,settings FROM machine_settings ORDER BY machine').fetchall()
    for identity, settings in rows:
        try:
            parsed = json.loads(settings)
            if not isinstance(parsed, dict):
                raise ValueError('旧版机器设置不是对象')
            if 'assigned_user' not in parsed:
                continue
            value = parsed.pop('assigned_user')
            name = normalize_person_name(value) if value is not None else ''
            if len(name) > 80:
                raise ValueError('旧版机器使用者名称过长')
        except (ValueError, TypeError) as error:
            raise sqlite3.DatabaseError('旧版机器使用者登记无法迁移') from error
        if name:
            if name not in names:
                names[name] = db.execute('INSERT INTO people(name) VALUES (?)', (name,)).lastrowid
            db.execute('INSERT INTO machine_assignees VALUES (?,?)', (identity, names[name]))
        db.execute('UPDATE machine_settings SET settings=? WHERE machine=?', (json.dumps(parsed), identity))


def pack_batch(db, cutoff, limit):
    db.execute("""CREATE TEMP TABLE batch (machine TEXT, at INTEGER, PRIMARY KEY(machine,at)) WITHOUT ROWID""")
    size = db.execute('INSERT INTO batch SELECT machine,at FROM host_ticks WHERE at<? ORDER BY at LIMIT ?',
                      (cutoff,limit)).rowcount
    if not size:
        return 0
    db.execute('INSERT OR IGNORE INTO history_machines(identity) SELECT DISTINCT machine FROM batch')
    db.execute("""
        INSERT OR IGNORE INTO gpu_generations(signature)
        SELECT DISTINCT json_extract(h.metrics,'$.gpu_generation') FROM batch b
        JOIN host_ticks h ON h.machine=b.machine AND h.at=b.at
        WHERE json_extract(h.metrics,'$.gpu_generation') IS NOT NULL
    """)
    descriptor = 'json_object(' + ','.join(
        f"'{field}',json_extract(g.metrics,'$.{field}')" for field in GPU_DESCRIPTOR_FIELDS
    ) + ')'
    gpu_rows = 'FROM batch b JOIN gpu_ticks g ON g.machine=b.machine AND g.at=b.at'
    db.execute(f'INSERT OR IGNORE INTO gpu_descriptors(details) SELECT DISTINCT {descriptor} {gpu_rows}')
    db.execute(f"""
        INSERT OR IGNORE INTO history_devices(machine,uuid)
        SELECT DISTINCT m.id,g.uuid {gpu_rows} JOIN history_machines m ON m.identity=b.machine
    """)
    hosts = db.execute("""
        INSERT INTO warm_host_ticks
        SELECT m.id,h.at,h.received_at,h.source_at,h.source,h.boot,h.epoch,h.status,k.id,
               json_remove(h.metrics,'$.gpu_generation')
        FROM batch b JOIN host_ticks h ON h.machine=b.machine AND h.at=b.at
        JOIN history_machines m ON m.identity=b.machine
        LEFT JOIN gpu_generations k ON k.signature=json_extract(h.metrics,'$.gpu_generation')
    """).rowcount
    fields = ','.join(f"json_extract(g.metrics,'$.{field}')" for field in GPU_SAMPLE_FIELDS)
    gpus = db.execute(f"""
        INSERT INTO warm_gpu_ticks
        SELECT m.id,g.at,d.id,k.id,{fields} {gpu_rows}
        JOIN history_machines m ON m.identity=b.machine
        JOIN history_devices d ON d.machine=m.id AND d.uuid=g.uuid
        JOIN gpu_descriptors k ON k.details={descriptor}
    """).rowcount
    if hosts != size or gpus != db.execute(f'SELECT COUNT(*) {gpu_rows}').fetchone()[0]:
        raise sqlite3.DatabaseError('温层整理前后记录数不符')
    db.execute('DELETE FROM host_ticks WHERE (machine,at) IN (SELECT machine,at FROM batch)')
    return hosts
