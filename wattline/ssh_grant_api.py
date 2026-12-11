"""HTTP endpoints for key management and bilateral history."""
from fastapi import Depends, Path, Query, Request
from fastapi.responses import JSONResponse
import sqlite3
from starlette.concurrency import run_in_threadpool

from .ssh_grants import (
    GrantError, KeyInput, KeySwitch, ReconcileInput, TargetInput, usage_pairs,
)
from .ssh_grant_transport import connection_info
from .ssh_public_key import KeyParserUnavailable, clean, person_public_key


def install_grant_api(app, service, same_origin_json, grant_access):
    grants, store = service.ssh_grants, service.ssh_grants.store

    def trusted(request: Request):
        if not grant_access(request):
            raise GrantError('untrusted_management',403)

    write = [Depends(same_origin_json), Depends(trusted)]

    @app.exception_handler(GrantError)
    async def grant_error(_request, error):
        return JSONResponse({'detail':{'code':error.code}}, status_code=error.status)

    async def call(fn, *args, **kwargs):
        if not service.registry_loaded:
            raise GrantError('provisioning_unavailable',503)
        try:
            return await fn(*args,**kwargs)
        except (OSError, sqlite3.Error):
            raise GrantError('provisioning_unavailable',503) from None

    @app.get('/api/ssh-grants/keys/{person}')
    async def keys(request: Request, person: int):
        return {'can_manage':grant_access(request), 'keys':await call(service.write,store.keys,person)}

    @app.post('/api/ssh-grants/keys/{person}',status_code=201,dependencies=write)
    async def add_key(person: int, body: KeyInput):
        try:
            if not clean(body.note):
                raise ValueError
            key, fp = await run_in_threadpool(person_public_key, body.public_key)
        except ValueError:
            raise GrantError('invalid_public_key',422) from None
        except KeyParserUnavailable:
            raise GrantError('provisioning_unavailable',503) from None
        return await call(grants.mutate,store.add_key,person,key,fp,body.note.strip())

    @app.put('/api/ssh-grants/keys/{person}/{key}',dependencies=write)
    async def switch_key(person: int, key: int, body: KeySwitch):
        return await call(grants.mutate,store.switch_key,person,key,body.enabled)

    @app.get('/api/ssh-grants/targets/{source}')
    async def target(request: Request, source: str):
        result = await call(grants.context,source)
        result['can_manage'] = grant_access(request)
        pin = result['target']
        if pin:
            result['connection'] = connection_info(source,pin)
        return result

    @app.put('/api/ssh-grants/targets/{source}',dependencies=write)
    async def change_target(source: str, body: TargetInput):
        try:
            endpoint = body.endpoint()
        except ValueError:
            raise GrantError('invalid_target',422) from None
        return await call(grants.bind_target,source,endpoint)

    @app.delete('/api/ssh-grants/targets/{source}',dependencies=write)
    async def forget_target(source: str):
        return await call(grants.mutate,store.forget_target,source,target=True)

    @app.get('/api/ssh-grants/history')
    async def history(person: int | None = None, source: str | None = None,
                      before: int | None = Query(None, ge=1), limit: int = Query(100,ge=1,le=200),
                      q: str | None = Query(None,max_length=160)):
        scope = None
        if source is not None:
            try:
                members = service.machine_sources(source)
                scope = [item.id for item in members] if members[0].id == source else [source]
            except KeyError:
                scope = [source]
        return await call(service.write,store.ledger,person,scope,before,limit,q)

    @app.get('/api/ssh-grants/usage')
    async def usage(person: int | None = Query(None,ge=1,le=2**53-1),
                    source: str | None = Query(None,max_length=256)):
        if (person is None) == (source is None):
            raise GrantError('invalid_grant_request',422)
        projection = grants.usage_projection()
        if source is not None:
            identities = tuple(identity for identity,(primary,_,_) in projection.items() if primary == source)
        else:
            identities = None
        return {'pairs':await call(service.write, store.usage, projection, dict(service.people), person, identities)}

    @app.get('/api/ssh-grants/usage/timeline')
    async def usage_timeline(machine: int = Query(ge=1,le=2**53-1),
                             person: int = Query(ge=1,le=2**53-1),
                             before: str | None = Query(None,pattern=r'^[0-9]{1,18}:[123]:[0-9]{1,18}$'),
                             limit: int = Query(50,ge=1,le=100)):
        cursor = tuple(map(int,before.split(':'))) if before else None
        return await call(service.write, store.projected_usage_timeline,machine,grants.usage_projection(),
                          person,cursor,limit)

    @app.get('/api/ssh-grants/requests/{request_id}')
    async def request_status(request_id: str = Path(pattern=r'^[A-Za-z0-9_-]{22}$')):
        return {'states':await call(service.write, store.request_states, request_id)}

    @app.get('/api/ssh-grants/history/{slot}/attempts')
    async def attempts(slot: int, before: int | None = Query(None,ge=1)):
        return await call(service.write,store.attempts,slot,before)

    @app.post('/api/ssh-grants/history/{slot}/removed',dependencies=write)
    async def removed(slot: int, body: ReconcileInput):
        return await call(service.write,store.reconcile,slot,body.version,body)

    @app.post('/api/ssh-grants/history/{slot}/inspect',dependencies=write)
    async def inspect(slot: int, body: ReconcileInput):
        return await call(grants.verify,slot,body.version)


def grant_snapshot(snapshot, summary, can_manage, projection):
    rows, has_history = summary
    pairs = usage_pairs(rows, projection, {item['id']:item['name'] for item in snapshot['people']})
    by_person, by_machine = {}, {}
    for pair in pairs.values():
        person, machine = pair['person_id'], pair['machine_id']
        by_person[person] = by_person.get(person,0) + 1
        if machine is not None:
            by_machine[machine] = by_machine.get(machine,0) + 1
    snapshot['ssh_grants'] = {'can_manage':can_manage,'has_history':has_history}
    for person in snapshot['people']:
        person['ssh_grant_machine_count'] = by_person.get(person['id'],0)
    for machine in snapshot['machines']:
        machine['ssh_grant_people_count'] = by_machine.get(machine['id'],0)
