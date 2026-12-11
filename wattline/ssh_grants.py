"""Transactional authorization for person SSH grants."""
import base64
import binascii
from contextlib import contextmanager
import hashlib
from ipaddress import ip_address
import json
import re
import secrets
import sqlite3

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from .assignment_history import assignment_state
from .groups import compute_key
from .managed_ssh import HostKey
from .ssh_public_key import clean

KEY_PREFIX = b'\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20'
RESIDUE = ('written', 'external', 'possible')
MAX_SQLITE_INT = (1 << 63) - 1

# Old explicit resends could acknowledge the same installed marker repeatedly.
# Keep the first evidenced date per old slot, not later indistinguishable receipts.
WRITTEN_EVIDENCE = """j.state='written' AND j.finished_at IS NOT NULL AND (
    json_type(j.authorization,'$.assignment_span') IS NOT NULL OR NOT EXISTS (
        SELECT 1 FROM ssh_grant_jobs older
        WHERE older.slot=j.slot AND older.id<j.id AND older.state='written'
          AND older.finished_at IS NOT NULL))"""


class GrantError(Exception):
    def __init__(self, code, status=409):
        self.code, self.status = code, status
        super().__init__(code)


def ed25519(value):
    """Preserve the existing structural check for Ed25519 target host pins."""
    if not clean(value):
        raise ValueError('invalid_ed25519')
    match = re.fullmatch(r' *ssh-ed25519 +([A-Za-z0-9+/=]+)(?: +.*)?', value)
    if match is None:
        raise ValueError('invalid_ed25519')
    try:
        raw = base64.b64decode(match[1], validate=True)
    except (binascii.Error, ValueError):
        raise ValueError('invalid_ed25519') from None
    if len(raw) != len(KEY_PREFIX) + 32 or not raw.startswith(KEY_PREFIX):
        raise ValueError('invalid_ed25519')
    key = 'ssh-ed25519 ' + base64.b64encode(raw).decode()
    return key, 'SHA256:' + base64.b64encode(hashlib.sha256(raw).digest()).decode().rstrip('=')


def validated_host(value):
    try:
        ip = ip_address(value)
        if '%' not in value and not ip.is_unspecified and not ip.is_multicast:
            return ip.compressed
        raise ValueError('invalid_host')
    except ValueError:
        host = value.removesuffix('.').lower()
        if not re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)*', host) or not all(
                0 < len(label) <= 63 and not label.startswith('-') and not label.endswith('-')
                for label in host.split('.')) or re.fullmatch(r'[0-9.]+', host):
            raise ValueError('invalid_host') from None
        return host


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True)


class KeyInput(Input):
    public_key: str = Field(max_length=4096)
    note: str = Field(default='', max_length=160)


class KeySwitch(Input):
    enabled: StrictBool


class TargetInput(Input):
    host: str = Field(max_length=128)
    port: int = Field(default=22, strict=True, ge=1, le=65535)
    account: str = Field(pattern=r'^[a-z_][a-z0-9_-]{0,31}$')
    host_key: str = Field(max_length=4096)

    def endpoint(self):
        if self.account in ('root', 'sudo') or not clean(self.host_key):
            raise ValueError('invalid_target')
        host = validated_host(self.host)
        parts = self.host_key.split()
        if len(parts) != 2:
            raise ValueError('invalid_target')
        pin = HostKey.parse(host, *parts)
        if pin.kind == 'ssh-ed25519':
            ed25519(self.host_key)
        key = f'{pin.kind} {base64.b64encode(base64.b64decode(pin.encoded)).decode()}'
        return host, self.port, self.account, key, pin.fingerprint


class ReconcileInput(Input):
    version: int = Field(strict=True, ge=0, le=MAX_SQLITE_INT)
    removed: StrictBool = False
    writer_stopped: StrictBool = False
    note: str = Field(default='', max_length=500)


def audit(db, now, action, resource=None, fingerprint=None, request_id=None):
    request_id = request_id or secrets.token_urlsafe(16)
    db.execute('INSERT INTO ssh_grant_audit(at,request_id,action,resource,fingerprint) VALUES (?,?,?,?,?)',
               (now, request_id, action, resource, fingerprint))
    return request_id


def retire_source(db, source):
    db.execute("""UPDATE ssh_grant_targets SET verified=0,suspended=1,version=version+1
                  WHERE generation IN (SELECT generation FROM ssh_grant_sources WHERE source=? AND retired=0)""",
               (source,))
    db.execute('UPDATE ssh_grant_sources SET retired=1,version=version+1 WHERE source=? AND retired=0', (source,))


def delete_keys(db, person):
    db.execute('DELETE FROM ssh_grant_keys WHERE person=?', (person,))
    db.execute('DELETE FROM ssh_grant_key_sets WHERE person=?', (person,))
    # Retain owners until unresolved slots clear. Re-use is checked transactionally on registration.


def local_rows(db, sql, args=()):
    cursor = db.cursor()
    cursor.row_factory = sqlite3.Row
    return [dict(row) for row in cursor.execute(sql, args)]


def one(db, sql, args=()):
    cursor = db.cursor()
    cursor.row_factory = sqlite3.Row
    row = cursor.execute(sql, args).fetchone()
    return dict(row) if row else None


class GrantStore:
    def __init__(self, history):
        self.history = history
        self.clock = history.clock

    @contextmanager
    def transaction(self, read=False):
        with self.history.connect(read=read) as db:
            db.row_factory = sqlite3.Row
            if not read:
                db.execute('BEGIN IMMEDIATE')
            yield db

    def sync_projection(self, states, observation=None, dirty=(), suspended=()):
        """An authorization epoch changes only with source membership, identity or qualification."""
        with self.transaction() as db:
            if observation is not None:
                db.execute("""INSERT INTO machine_observations(machine,boot,scope,container_id,at) VALUES (?,?,?,?,?)
                    ON CONFLICT(machine) DO UPDATE SET boot=excluded.boot,scope=excluded.scope,
                    container_id=excluded.container_id,at=excluded.at WHERE excluded.at>=machine_observations.at""",
                           observation)
            before = {row['source']:row for row in db.execute('SELECT * FROM ssh_grant_sources WHERE retired=0')}
            for source in before.keys() - states.keys():
                retire_source(db, source)
            for source, (identity, projection, eligible) in states.items():
                encoded = json.dumps(projection, separators=(',', ':'))
                row = before.get(source)
                if row and (row['identity'] != identity or json.loads(row['projection'])[3:] != projection[3:]):
                    retire_source(db, source)
                    row = None
                if row is None:
                    db.execute('INSERT INTO ssh_grant_sources(source,identity,projection,eligible) VALUES (?,?,?,?)',
                               (source, identity, encoded, eligible))
                elif ((row['projection'], row['eligible']) != (encoded, eligible) or source in dirty):
                    db.execute('UPDATE ssh_grant_sources SET projection=?,eligible=?,version=version+1 WHERE generation=?',
                               (encoded, eligible, row['generation']))
                    if (row['eligible'] and not eligible) or source in suspended:
                        db.execute('UPDATE ssh_grant_targets SET suspended=1,version=version+1 WHERE generation=?',
                                   (row['generation'],))

    @staticmethod
    def source(db, source):
        return one(db, 'SELECT * FROM ssh_grant_sources WHERE source=? AND retired=0', (source,))

    @staticmethod
    def target_for(db, generation):
        return one(db, 'SELECT * FROM ssh_grant_targets WHERE generation=?', (generation,))

    def target_epoch(self, db, source):
        row = self.source(db, source)
        if row is None:
            raise GrantError('source_missing', 404)
        if not row['eligible']:
            raise GrantError('target_ineligible')
        target = self.target_for(db, row['generation'])
        return row['generation'], row['version'], target['version'] if target else None

    def candidate_epoch(self, source):
        with self.transaction(read=True) as db:
            return self.target_epoch(db, source)

    @staticmethod
    def bump_sibling_sources(db, source, projection):
        # A sibling binding appearing and disappearing is an ABA for the projection.
        for member in json.loads(projection)[1]:
            if member != source:
                db.execute('UPDATE ssh_grant_sources SET version=version+1 WHERE source=? AND retired=0', (member,))

    def set_target(self, source, endpoint, expected_epoch=None):
        with self.transaction() as db:
            epoch = self.target_epoch(db, source)
            if expected_epoch is not None and epoch != expected_epoch:
                raise GrantError('target_verification_required')
            generation = epoch[0]
            old = self.target_for(db, generation)
            try:
                db.execute("""INSERT INTO ssh_grant_targets(generation,host,port,account,host_key,host_fp,verified)
                    VALUES (?,?,?,?,?,?,1) ON CONFLICT(generation) DO UPDATE SET host=excluded.host,port=excluded.port,
                    account=excluded.account,host_key=excluded.host_key,host_fp=excluded.host_fp,
                    verified=1,suspended=0,version=version+1""", (generation, *endpoint))
            except sqlite3.IntegrityError:
                raise GrantError('target_duplicate') from None
            self.bump_sibling_sources(db, source, self.source(db, source)['projection'])
            now = self.clock()
            audit(db, now, 'target_verified', source, endpoint[-1])
            if old and old['host_fp'] != endpoint[-1]:
                audit(db, now, 'target_previous_pin', source, old['host_fp'])
            return self.target_for(db, generation)

    def forget_target(self, source):
        with self.transaction() as db:
            row = self.source(db, source)
            if row is None:
                raise GrantError('source_missing', 404)
            target = self.target_for(db, row['generation'])
            if target is not None and target['verified']:
                db.execute('UPDATE ssh_grant_targets SET verified=0,suspended=1,version=version+1 WHERE generation=?',
                           (row['generation'],))
                self.bump_sibling_sources(db, source, row['projection'])
                audit(db, self.clock(), 'target_forgotten', source, target['host_fp'])
            return {'forgotten': True}

    def binding(self, db, source):
        row = self.source(db, source)
        if not row or not row['eligible']:
            raise GrantError('target_ineligible')
        target = self.target_for(db, row['generation'])
        if not target or not target['verified'] or target['suspended']:
            raise GrantError('target_verification_required')
        if self.binding_count(db, row) != 1:
            raise GrantError('target_ambiguous')
        return row, target

    @staticmethod
    def binding_count(db, row):
        members = json.loads(row['projection'])[1]
        marks = ','.join('?' for _ in members)
        return db.execute(f"""SELECT count(*) FROM ssh_grant_targets t JOIN ssh_grant_sources s USING(generation)
                     WHERE t.verified=1 AND s.retired=0 AND s.source IN ({marks})""", members).fetchone()[0]

    def keys(self, person):
        with self.transaction(read=True) as db:
            return local_rows(db, 'SELECT * FROM ssh_grant_keys WHERE person=? ORDER BY id', (person,))

    @staticmethod
    def bump_keys(db, person):
        db.execute("""INSERT INTO ssh_grant_key_sets VALUES (?,1)
                   ON CONFLICT(person) DO UPDATE SET version=version+1""", (person,))

    def add_key(self, person, key, fingerprint, note):
        with self.transaction() as db:
            if db.execute('SELECT 1 FROM people WHERE id=?', (person,)).fetchone() is None:
                raise GrantError('person_missing', 404)
            owner = db.execute('SELECT person FROM ssh_grant_owners WHERE fingerprint=?', (fingerprint,)).fetchone()
            if owner and owner[0] != person:
                active = db.execute('SELECT 1 FROM people WHERE id=?', (owner[0],)).fetchone()
                unresolved = db.execute("""SELECT 1 FROM ssh_grant_slots s WHERE person=? AND fingerprint=?
                    AND (status IN ('written','external','possible') OR external=1 OR uncertain=1
                         OR EXISTS (SELECT 1 FROM ssh_grant_jobs j WHERE j.slot=s.id AND j.state IN ('queued','sending')))
                    LIMIT 1""", (owner[0], fingerprint)).fetchone()
                if active or unresolved:
                    raise GrantError('key_owned')
            current = one(db, 'SELECT * FROM ssh_grant_keys WHERE person=? AND fingerprint=?', (person, fingerprint))
            if current:
                raise GrantError('key_duplicate')
            db.execute('INSERT OR REPLACE INTO ssh_grant_owners VALUES (?,?)', (fingerprint, person))
            key_id = db.execute("""INSERT INTO ssh_grant_keys(person,fingerprint,public_key,note,enabled_at)
                              VALUES (?,?,?,?,?)""", (person, fingerprint, key, note, self.clock())).lastrowid
            self.bump_keys(db, person)
            audit(db, self.clock(), 'key_registered', str(person), fingerprint)
            return one(db, 'SELECT * FROM ssh_grant_keys WHERE id=?', (key_id,))

    def switch_key(self, person, key_id, enabled):
        with self.transaction() as db:
            row = one(db, 'SELECT * FROM ssh_grant_keys WHERE person=? AND id=?', (person, key_id))
            if not row:
                raise GrantError('key_missing', 404)
            if enabled != (row['disabled_at'] is None):
                now = self.clock()
                if enabled:
                    db.execute('UPDATE ssh_grant_keys SET enabled_at=?,disabled_at=NULL WHERE id=?', (now, key_id))
                else:
                    db.execute('UPDATE ssh_grant_keys SET disabled_at=? WHERE id=?', (now, key_id))
                self.bump_keys(db, person)
                audit(db, now, 'key_enabled' if enabled else 'key_disabled', str(person), row['fingerprint'])
            return one(db, 'SELECT * FROM ssh_grant_keys WHERE id=?', (key_id,))

    @staticmethod
    def assignment_revision(db, identity):
        return db.execute("""SELECT coalesce(max(id),0) FROM resource_change_log
                          WHERE resource=? AND field IN ('assignees','lifecycle')""", (compute_key(identity),)).fetchone()[0]

    @staticmethod
    def candidates(db, people):
        versions, keys = [], []
        for person in sorted(people):
            if db.execute('SELECT 1 FROM people WHERE id=?', (person,)).fetchone() is None:
                raise GrantError('person_missing')
            row = db.execute('SELECT version FROM ssh_grant_key_sets WHERE person=?', (person,)).fetchone()
            versions.append([person, row[0] if row else 0])
            keys.extend(local_rows(db, """SELECT person,id,fingerprint,public_key FROM ssh_grant_keys
                                    WHERE person=? AND disabled_at IS NULL ORDER BY id""", (person,)))
        return versions, keys

    @staticmethod
    def authorization(source, target):
        return {'generation':source['generation'], 'identity':source['identity'],
                'source_version':source['version'], 'target_version':target['version']}

    @staticmethod
    def endpoint(target):
        return {key:target[key] for key in ('host','port','account','host_key','host_fp')}

    @staticmethod
    def assignment_span(db, identity, person):
        return db.execute("""SELECT id FROM resource_assignment_spans WHERE
            resource_kind='compute' AND resource_key=? AND person_id=? AND ended_at IS NULL""",
            (identity, person)).fetchone()

    def assignment_saved(self, db, source, identity, old_people, people, machine_name,
                         trusted, managed_endpoint=None):
        """Called inside the transaction that saved the assignment."""
        selected = set(people) - set(old_people)
        if not selected:
            return None
        versions, keys = self.candidates(db, selected)
        if not keys:
            return None
        result = {'source':source, 'jobs':[], 'problems':[], 'already_handled':0}

        def problem(code):
            if code not in result['problems']:
                result['problems'].append(code)

        if not trusted:
            problem('untrusted_management')
            return result
        now = self.clock()
        request = audit(db, now, 'assignment_grants', source)
        result['request_id'] = request
        try:
            row, target = self.binding(db, source)
            auth, endpoint = self.authorization(row, target), self.endpoint(target)
        except GrantError as error:
            row = self.source(db, source)
            if (error.code != 'target_verification_required' or managed_endpoint is None
                    or self.target_for(db,row['generation']) is not None
                    or self.binding_count(db,row) != 0):
                code = 'target_ambiguous' if row and self.binding_count(db,row) > 1 else error.code
                problem(code)
                audit(db,now,code,source,request_id=request)
                return result
            auth = {'generation':row['generation'],'identity':row['identity'],
                    'source_version':row['version'],'target_version':None}
            endpoint = dict(zip(('host','port','account','host_key','host_fp'),managed_endpoint,strict=True))
        if auth['identity'] != identity:
            problem('target_ineligible')
            audit(db,now,'target_ineligible',source,request_id=request)
            return result

        versions = dict(versions)
        instance = db.execute('SELECT instance FROM ssh_grant_meta WHERE id=1').fetchone()[0]
        for key in keys:
            person, fp = key['person'], key['fingerprint']
            span = self.assignment_span(db, identity, person)
            if not span:  # A violated assignment invariant must roll back the whole save.
                raise sqlite3.IntegrityError('missing assignment span')
            matching = self.remote_slots(db, endpoint, fp)
            gen = auth['generation']
            host, port, pin, host_fp, account = (endpoint[k] for k in ('host','port','host_key','host_fp','account'))
            duplicate, blocked = False, None
            for other in matching:
                same = (other['generation'],other['host'],other['port'],other['host_fp'],other['person']) == (
                    gen,host,port,host_fp,person)
                attempt = one(db, 'SELECT * FROM ssh_grant_jobs WHERE id=?', (other['current_job'],))
                if attempt and attempt['state'] == 'queued' and not self.authorized_job(db,attempt,other):
                    self.finish_in(db,attempt,'cancelled')
                elif attempt and attempt['state'] in ('queued','sending'):
                    blocked = 'grant_in_flight'
                    break
                if other['uncertain'] or other['status'] == 'possible':
                    blocked = 'grant_uncertain'
                    break
                if other['status'] in ('written','external') or other['external']:
                    if same:
                        duplicate = True
                    else:
                        blocked = 'prior_target_requires_review'
                        break
            if blocked:
                problem(blocked)
                audit(db,now,blocked,source,fp,request)
                continue
            if duplicate:
                result['already_handled'] += 1
                continue
            marker = f'wattline:{instance}:{person}:{key["id"]}'
            name = db.execute('SELECT name FROM people WHERE id=?',(person,)).fetchone()[0]
            db.execute("""INSERT INTO ssh_grant_slots(generation,source,machine_name,host,port,host_key,host_fp,
                account,fingerprint,person,person_name,marker,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(generation,host,port,host_fp,account,fingerprint,person) DO NOTHING""",
                (gen,source,machine_name,host,port,pin,host_fp,account,fp,person,name,marker,now))
            slot = db.execute("""SELECT id FROM ssh_grant_slots WHERE generation=? AND host=? AND port=?
                AND host_fp=? AND account=? AND fingerprint=? AND person=?""",
                (gen,host,port,host_fp,account,fp,person)).fetchone()[0]
            version = dict(auth, assignment_span=span[0], key_version=versions[person])
            job = db.execute("""INSERT INTO ssh_grant_jobs(slot,request_id,key_id,public_key,authorization,state,queued_at)
                VALUES (?,?,?,?,?,'queued',?)""",
                (slot,request,key['id'],key['public_key'],json.dumps(version),now)).lastrowid
            result['jobs'].append(job)
            db.execute("""UPDATE ssh_grant_slots SET current_job=?,version=version+1,updated_at=?,audit_id=?,evidence=NULL
                WHERE id=?""", (job,now,request,slot))
            db.execute("""UPDATE ssh_grant_slots SET version=version+1,evidence=NULL
                WHERE id<>? AND host_fp=? AND account=? AND fingerprint=?""", (slot,host_fp,account,fp))
            audit(db,now,'queued',source,fp,request)
        return result

    @staticmethod
    def remote_slots(db, endpoint, fingerprint):
        return local_rows(db, """SELECT * FROM ssh_grant_slots WHERE account=? AND fingerprint=?
            AND (host_fp=? OR (host=? AND port=?))""",
            (endpoint['account'],fingerprint,endpoint['host_fp'],endpoint['host'],endpoint['port']))

    def job_target(self, db, auth, slot):
        source = self.source(db, slot['source'])
        if not source or not source['eligible'] or (
            source['generation'],source['identity'],source['version']
        ) != (auth['generation'],auth['identity'],auth['source_version']):
            raise GrantError('target_ineligible')
        if auth['target_version'] is None and self.target_for(db,source['generation']) is None:
            if self.binding_count(db,source):
                raise GrantError('target_ambiguous')
            return source, None
        _, target = self.binding(db, slot['source'])
        # First-use jobs can share the initial verified binding only. Never inherit a replacement.
        expected = auth['target_version'] if auth['target_version'] is not None else 1
        if expected != target['version'] or self.endpoint(target) != self.endpoint(slot):
            raise GrantError('target_verification_required')
        return source, target

    def finish_in(self, db, job, result, external=False):
        now = self.clock()
        db.execute('UPDATE ssh_grant_jobs SET state=?,finished_at=? WHERE id=?', (result,now,job['id']))
        slot = one(db, 'SELECT * FROM ssh_grant_slots WHERE id=?', (job['slot'],))
        if slot['current_job'] == job['id']:
            status, uncertainty, outside = slot['status'], slot['uncertain'], slot['external']
            if result == 'written':
                status, outside = 'written', external
            elif result == 'external':
                status, outside = ('possible' if uncertainty else 'external'), True
            elif result == 'possible':
                status, uncertainty = 'possible', 1
            elif status == 'none':
                status = result
            db.execute("""UPDATE ssh_grant_slots SET status=?,uncertain=?,external=?,updated_at=?,
                          version=version+1 WHERE id=?""", (status,uncertainty,outside,now,slot['id']))
        audit(db,now,result,slot['source'],slot['fingerprint'],job['request_id'])

    def authorized_job(self, db, job, slot):
        auth = json.loads(job['authorization'])
        try:
            source, _ = self.job_target(db, auth, slot)
            identity = source['identity']
            person = slot['person']
            versions,keys = self.candidates(db,[person])
            if 'assignment_span' in auth:
                occurrence = self.assignment_span(db, identity, person)
                assigned = bool(occurrence and occurrence[0] == auth['assignment_span'])
            else:
                assigned = (self.assignment_revision(db,identity) == auth['assignment_revision']
                            and person in assignment_state(db,identity)['person_ids'])
            return (assigned and versions[0][1] == auth['key_version']
                    and any(k['id']==job['key_id'] and k['public_key']==job['public_key']
                            and k['fingerprint']==slot['fingerprint'] for k in keys)
                    and slot['current_job']==job['id'])
        except GrantError:
            return False

    def dispatch_check(self, job_id):
        with self.transaction(read=True) as db:
            job = one(db, "SELECT * FROM ssh_grant_jobs WHERE id=? AND state='sending'", (job_id,))
            if not job:
                return None
            slot = one(db, 'SELECT * FROM ssh_grant_slots WHERE id=?', (job['slot'],))
            if not self.authorized_job(db,job,slot):
                return None
            auth = json.loads(job['authorization'])
            _, target = self.job_target(db, auth, slot)
            return {'source':slot['source'], 'managed':auth['target_version'] is None, 'verify_epoch':(auth['generation'],auth['source_version'],None)
                    if target is None else None}

    def begin(self):
        with self.transaction() as db:
            job = one(db, "SELECT * FROM ssh_grant_jobs WHERE state='queued' ORDER BY id LIMIT 1")
            if not job:
                return None
            slot = one(db, 'SELECT * FROM ssh_grant_slots WHERE id=?', (job['slot'],))
            if not self.authorized_job(db,job,slot):
                self.finish_in(db,job,'cancelled')
                return {}
            now = self.clock()
            db.execute("UPDATE ssh_grant_jobs SET state='sending',sending_at=? WHERE id=?", (now,job['id']))
            db.execute('UPDATE ssh_grant_slots SET version=version+1,updated_at=? WHERE id=?', (now,slot['id']))
            audit(db,now,'sending',slot['source'],slot['fingerprint'],job['request_id'])
            return {'job':job['id'], 'target':self.endpoint(slot),'key':job['public_key'],
                    'fingerprint':slot['fingerprint'],'marker':slot['marker']}

    def finish(self, job_id, result, external=False):
        if result not in ('written','external','possible','failed','cancelled'):
            raise ValueError('invalid_grant_result')
        with self.transaction() as db:
            job = one(db, "SELECT * FROM ssh_grant_jobs WHERE id=? AND state='sending'", (job_id,))
            if job:
                self.finish_in(db,job,result,external)

    def recover(self):
        with self.transaction() as db:
            for job in local_rows(db, "SELECT * FROM ssh_grant_jobs WHERE state='sending'"):
                self.finish_in(db,job,'possible')
            for job in local_rows(db, "SELECT * FROM ssh_grant_jobs WHERE state='queued'"):
                slot = one(db, 'SELECT * FROM ssh_grant_slots WHERE id=?', (job['slot'],))
                if not self.authorized_job(db, job, slot):
                    self.finish_in(db,job,'cancelled')

    def context(self, source):
        with self.transaction(read=True) as db:
            row = self.source(db,source)
            if row is None:
                raise GrantError('source_missing',404)
            target = self.target_for(db,row['generation'])
            try:
                self.binding(db,source)
                writable = True
            except GrantError:
                writable = False
            return {'target':target, 'eligible':bool(row['eligible']), 'writable':writable,
                    'generation':row['generation'], 'primary':json.loads(row['projection'])[0],
                    'sources':json.loads(row['projection'])[1]}

    def ledger(self, person=None, sources=None, before=None, limit=200, query=None):
        where, args = ['1'], []
        if person is not None:
            where.append('s.person=?')
            args.append(person)
        if sources is not None:
            where.append('s.source IN ('+','.join('?' for _ in sources)+')')
            args.extend(sources)
        if before is not None:
            where.append('s.id<?')
            args.append(before)
        if query:
            where.append("instr(lower(s.machine_name || ' ' || s.person_name || ' ' || s.host || ':' || s.port || "
                         "' ' || s.account || ' ' || s.host_fp || ' ' || s.fingerprint),lower(?))>0")
            args.append(query.strip())
        with self.transaction(read=True) as db:
            rows = local_rows(db, """SELECT s.*,j.state AS attempt_state
                          FROM ssh_grant_slots s LEFT JOIN ssh_grant_jobs j ON s.current_job=j.id WHERE """ +
                          ' AND '.join(where)+' ORDER BY s.id DESC LIMIT ?', (*args,limit+1))
            for row in rows[:limit]:
                row['attempts'] = local_rows(db, """SELECT id,request_id,state,queued_at,sending_at,finished_at
                             FROM ssh_grant_jobs WHERE slot=? ORDER BY id DESC LIMIT 50""", (row['id'],))
            return {'slots':rows[:limit], 'next_before':rows[limit-1]['id'] if len(rows)>limit else None}

    def verification_slot(self, db, slot_id, version):
        slot = one(db, 'SELECT * FROM ssh_grant_slots WHERE id=?', (slot_id,))
        if not slot:
            raise GrantError('slot_missing',404)
        active = db.execute("""SELECT 1 FROM ssh_grant_jobs j JOIN ssh_grant_slots s ON j.slot=s.id
                          WHERE s.host_fp=? AND s.account=? AND s.fingerprint=?
                          AND j.state IN ('queued','sending') LIMIT 1""",
                            (slot['host_fp'],slot['account'],slot['fingerprint'])).fetchone()
        if slot['version'] != version or active:
            raise GrantError('ledger_stale')
        return slot

    def read_verification(self, slot_id, version):
        with self.transaction(read=True) as db:
            return self.verification_slot(db, slot_id, version)

    def reconcile(self, slot_id, version, body=None, *, evidence=None):
        with self.transaction() as db:
            slot = self.verification_slot(db, slot_id, version)
            now = self.clock()
            if evidence is not None:
                request = audit(db,now,'observed',slot['source'],slot['fingerprint'])
                db.execute("""UPDATE ssh_grant_slots SET evidence=?,checked_at=?,version=version+1,audit_id=?
                              WHERE id=?""", (json.dumps(evidence),now,request,slot_id))
            else:
                if not body.removed or not clean(body.note) or slot['status'] not in RESIDUE:
                    raise GrantError('removal_evidence_required')
                if slot['uncertain'] and not body.writer_stopped:
                    raise GrantError('writer_stop_required')
                request = audit(db,now,'confirmed_removed',slot['source'],slot['fingerprint'])
                db.execute("""UPDATE ssh_grant_slots SET status='removed',external=0,uncertain=0,checked_at=?,
                            note=?,version=version+1,updated_at=?,audit_id=? WHERE id=?""",
                            (now,body.note,now,request,slot_id))
            return one(db, 'SELECT * FROM ssh_grant_slots WHERE id=?', (slot_id,))

    def attempts(self, slot, before=None):
        with self.transaction(read=True) as db:
            rows = local_rows(db, """SELECT id,request_id,state,queued_at,sending_at,finished_at
                FROM ssh_grant_jobs WHERE slot=? AND (? IS NULL OR id<?) ORDER BY id DESC LIMIT 51""",
                (slot,before,before))
            return {'attempts':rows[:50], 'next_before':rows[49]['id'] if len(rows)>50 else None}

    @staticmethod
    def written_pairs(db, person=None, identities=None):
        if identities == ():
            return []
        where, args = [], []
        if person is not None:
            where.append('s.person=?')
            args.append(person)
        if identities is not None:
            where.append('p.identity IN ('+','.join('?' for _ in identities)+')')
            args.extend(identities)
        sql = """SELECT p.identity, p.generation, s.machine_name, s.person, s.person_name, max(j.finished_at) AS written_at
            FROM ssh_grant_slots s JOIN ssh_grant_sources p USING(generation)
            JOIN ssh_grant_jobs j ON j.slot=s.id WHERE """ + WRITTEN_EVIDENCE
        if where:
            sql += ' AND ' + ' AND '.join(where)
        return local_rows(db, sql+' GROUP BY s.id ORDER BY s.id DESC',args)

    def usage(self, projection, people, person=None, identities=None):
        with self.transaction(read=True) as db:
            rows = self.written_pairs(db,person,identities)
            pairs = usage_pairs(rows, projection, people)
            if not pairs:
                return []
            where = ["resource_kind='compute'", "entry_kind='person'", "ended_at IS NOT NULL"]
            args = []
            if person is not None:
                where.append('person_id=?')
                args.append(person)
            if identities is not None:
                where.append('resource_key IN ('+','.join('?' for _ in identities)+')')
                args.extend(identities)
            for resource, person_id, ended in db.execute(
                'SELECT resource_key,person_id,max(ended_at) FROM resource_assignment_spans WHERE '
                + ' AND '.join(where) + ' GROUP BY resource_key,person_id', args
            ):
                current = projection.get(resource)
                pair = pairs.get((current[2] if current else resource, person_id))
                if pair is not None and (pair['last_released_at'] is None or ended > pair['last_released_at']):
                    pair['last_released_at'] = ended
        return list(pairs.values())

    def projected_usage_timeline(self, generation, projection, person, before, limit):
        # Use a grant generation as the public handle rather than exposing the host's machine ID.
        with self.transaction(read=True) as db:
            row = db.execute('SELECT identity FROM ssh_grant_sources WHERE generation=?',(generation,)).fetchone()
        if row is None:
            raise GrantError('usage_missing',404)
        identity = row[0]
        primary_key = projection.get(identity,(None,None,identity))[2]
        identities = tuple(key for key,(_,_,primary) in projection.items() if primary == primary_key)
        return self.usage_timeline(identities or (identity,),person,before,limit)

    def usage_timeline(self, identities, person, before, limit):
        """Serve the same bounded event stream from either detail view."""
        params = ','.join('?' for _ in identities)
        events = f"""WITH spans AS (
            SELECT id, started_at, start_known, ended_at FROM resource_assignment_spans
            WHERE resource_kind='compute' AND entry_kind='person'
                AND person_id=? AND resource_key IN ({params})
        ), events AS (
            SELECT started_at AS at, 1 AS kind, id, started_at AS span_start, ended_at AS span_end
                FROM spans WHERE start_known=1 AND started_at IS NOT NULL
            UNION ALL
            SELECT j.finished_at, 2, j.id, NULL, NULL FROM ssh_grant_jobs j
                JOIN ssh_grant_slots s ON s.id=j.slot JOIN ssh_grant_sources p USING(generation)
                WHERE s.person=? AND p.identity IN ({params}) AND {WRITTEN_EVIDENCE}
            UNION ALL
            SELECT ended_at, 3, id, CASE WHEN start_known=1 THEN started_at END, ended_at
                FROM spans WHERE ended_at IS NOT NULL
        )"""
        args = (person,*identities,person,*identities)
        with self.transaction(read=True) as db:
            oldest, latest, used, undated_open = db.execute(events + """
                SELECT min(at),max(at),max(kind=2),EXISTS (
                    SELECT 1 FROM spans WHERE ended_at IS NULL AND (start_known=0 OR started_at IS NULL)
                ) FROM events""", args).fetchone()
            if not used:
                raise GrantError('usage_missing', 404)
            window = ' WHERE (at, kind, id) < (?, ?, ?)' if before is not None else ''
            rows = db.execute(events + ' SELECT at,kind,id,span_start,span_end FROM events' + window +
                              ' ORDER BY at DESC,kind DESC,id DESC LIMIT ?', (*args,*(before or ()),limit+1)).fetchall()
        return {'events':[{'at':at,'type':('assigned','delivered','released')[kind-1],
                           **({'span':{'id':str(id),'start':start,'end':end}} if kind != 2 else {})}
                          for at,kind,id,start,end in rows[:limit]],
                'oldest_at':oldest, 'latest_at':latest, 'undated_open':bool(undated_open),
                'next_before':':'.join(map(str,rows[limit-1][:3])) if len(rows)>limit else None}

    def summary(self):
        with self.transaction(read=True) as db:
            rows = self.written_pairs(db)
            has_history = db.execute('SELECT 1 FROM ssh_grant_slots LIMIT 1').fetchone() is not None
            return rows,has_history

    def request_states(self, request_id):
        with self.transaction(read=True) as db:
            return dict(db.execute("SELECT state,count(*) FROM ssh_grant_jobs WHERE request_id=? GROUP BY state",
                                   (request_id,)))


def usage_pairs(rows, projection, people):
    pairs = {}
    for row in rows:
        identity, person = row['identity'], row['person']
        id, name, stable_id = projection.get(identity,(None,row['machine_name'],identity))
        # Project live merged sources to one machine while keeping durable source identity for history.
        key = (stable_id,person)
        pair = pairs.setdefault(key, {'machine_id':id, 'machine_key':row['generation'], 'machine_name':name,
                            'person_id':person, 'person_name':people.get(person,row['person_name']),
                            'last_delivered_at':row['written_at'], 'last_released_at':None})
        pair['last_delivered_at'] = max(pair['last_delivered_at'],row['written_at'])
    return pairs
