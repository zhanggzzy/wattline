"""Durable SSH grant state, independent of removable inventory and people."""
GRANT_SCHEMA = (
    """CREATE TABLE ssh_grant_meta (id INTEGER PRIMARY KEY CHECK(id=1), instance TEXT NOT NULL)""",
    "INSERT INTO ssh_grant_meta VALUES (1, lower(hex(randomblob(16))))",
    """CREATE TABLE ssh_grant_sources (
        generation INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, identity TEXT NOT NULL,
        projection TEXT NOT NULL, eligible INTEGER NOT NULL, version INTEGER NOT NULL DEFAULT 1,
        retired INTEGER NOT NULL DEFAULT 0)""",
    """CREATE UNIQUE INDEX ssh_grant_live_source ON ssh_grant_sources(source) WHERE retired=0""",
    """CREATE TABLE ssh_grant_targets (
        generation INTEGER PRIMARY KEY REFERENCES ssh_grant_sources(generation),
        host TEXT NOT NULL, port INTEGER NOT NULL, account TEXT NOT NULL, host_key TEXT NOT NULL,
        host_fp TEXT NOT NULL, verified INTEGER NOT NULL, suspended INTEGER NOT NULL DEFAULT 0,
        version INTEGER NOT NULL DEFAULT 1)""",
    """CREATE UNIQUE INDEX ssh_grant_active_pin ON ssh_grant_targets(host_fp,account) WHERE verified=1""",
    """CREATE UNIQUE INDEX ssh_grant_active_endpoint ON ssh_grant_targets(host,port,account) WHERE verified=1""",
    """CREATE TABLE ssh_grant_key_sets (person INTEGER PRIMARY KEY, version INTEGER NOT NULL)""",
    """CREATE TABLE ssh_grant_keys (
        id INTEGER PRIMARY KEY AUTOINCREMENT, person INTEGER NOT NULL, fingerprint TEXT NOT NULL,
        public_key TEXT NOT NULL, note TEXT NOT NULL, enabled_at INTEGER NOT NULL, disabled_at INTEGER,
        UNIQUE(person,fingerprint))""",
    """CREATE TABLE ssh_grant_owners (fingerprint TEXT PRIMARY KEY, person INTEGER NOT NULL)""",
    """CREATE TABLE ssh_grant_previews (
        id TEXT PRIMARY KEY, expires INTEGER NOT NULL, state TEXT NOT NULL)""",
    """CREATE TABLE ssh_grant_slots (
        id INTEGER PRIMARY KEY, generation INTEGER NOT NULL REFERENCES ssh_grant_sources(generation),
        source TEXT NOT NULL, machine_name TEXT NOT NULL, host TEXT NOT NULL, port INTEGER NOT NULL,
        host_key TEXT NOT NULL, host_fp TEXT NOT NULL, account TEXT NOT NULL, fingerprint TEXT NOT NULL,
        person INTEGER NOT NULL, person_name TEXT NOT NULL, marker TEXT NOT NULL,
        version INTEGER NOT NULL DEFAULT 0, current_job INTEGER, status TEXT NOT NULL DEFAULT 'none',
        external INTEGER NOT NULL DEFAULT 0, uncertain INTEGER NOT NULL DEFAULT 0, checked_at INTEGER,
        note TEXT, evidence TEXT, audit_id TEXT, updated_at INTEGER NOT NULL,
        UNIQUE(generation,host,port,host_fp,account,fingerprint,person))""",
    """CREATE INDEX ssh_grant_remote ON ssh_grant_slots(host_fp,account,fingerprint)""",
    """CREATE INDEX ssh_grant_endpoint ON ssh_grant_slots(host,port,account,fingerprint)""",
    """CREATE INDEX ssh_grant_person ON ssh_grant_slots(person)""",
    """CREATE TABLE ssh_grant_jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, slot INTEGER NOT NULL REFERENCES ssh_grant_slots(id),
        request_id TEXT NOT NULL, key_id INTEGER NOT NULL, public_key TEXT NOT NULL,
        authorization TEXT NOT NULL, state TEXT NOT NULL, queued_at INTEGER NOT NULL,
        sending_at INTEGER, finished_at INTEGER)""",
    """CREATE INDEX ssh_grant_job_state ON ssh_grant_jobs(state,id)""",
    """CREATE INDEX ssh_grant_job_slot ON ssh_grant_jobs(slot,id)""",
    """CREATE TABLE ssh_grant_audit (
        id INTEGER PRIMARY KEY, at INTEGER NOT NULL, request_id TEXT NOT NULL,
        action TEXT NOT NULL, resource TEXT, fingerprint TEXT)""",
)

GRANT_TABLES = tuple(statement.split()[2] for statement in GRANT_SCHEMA if statement.startswith('CREATE TABLE'))
GRANT_INDEXES = ('ssh_grant_live_source', 'ssh_grant_active_pin', 'ssh_grant_active_endpoint',
                 'ssh_grant_remote', 'ssh_grant_endpoint', 'ssh_grant_person', 'ssh_grant_job_state', 'ssh_grant_job_slot')
