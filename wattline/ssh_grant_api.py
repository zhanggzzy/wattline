"""HTTP endpoints for explicit provisioning and bilateral history."""
from fastapi import Depends, Query, Request
from fastapi.responses import JSONResponse
import sqlite3
from starlette.concurrency import run_in_threadpool

from .ssh_grants import (
    ConfirmInput, GrantError, KeyInput, KeySwitch, PreviewInput, ReconcileInput, TargetInput,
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
        async with service.settings_lock:
            await call(grants.sync)
            result = await call(service.write,store.context,source)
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
        return await call(grants.bind_target,source,endpoint,body.verified)

    @app.delete('/api/ssh-grants/targets/{source}',dependencies=write)
    async def forget_target(source: str):
        return await call(grants.mutate,store.forget_target,source,target=True)

    @app.post('/api/ssh-grants/previews/{source}',dependencies=write)
    async def preview(source: str, body: PreviewInput):
        return await call(grants.mutate,store.preview,source,body.action,body.person_ids,target=True)

    @app.post('/api/ssh-grants/confirm',status_code=202,dependencies=write)
    async def confirm(body: ConfirmInput):
        return await call(grants.confirm,body.preview_id)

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

    @app.get('/api/ssh-grants/history/{slot}/attempts')
    async def attempts(slot: int, before: int | None = Query(None,ge=1)):
        return await call(service.write,store.attempts,slot,before)

    @app.post('/api/ssh-grants/history/{slot}/removed',dependencies=write)
    async def removed(slot: int, body: ReconcileInput):
        return await call(service.write,store.reconcile,slot,body.version,body)

    @app.post('/api/ssh-grants/history/{slot}/inspect',dependencies=write)
    async def inspect(slot: int, body: ReconcileInput):
        return await call(grants.verify,slot,body.version)


def grant_snapshot(snapshot, summary, can_manage):
    by_person, by_source, has_history = summary
    snapshot['ssh_grants'] = {'can_manage':can_manage,'has_history':has_history}
    for person in snapshot['people']:
        person['ssh_grant_machine_count'] = by_person.get(person['id'],0)
    for machine in snapshot['machines']:
        members = [source['id'] for source in machine['sources']] or [machine['id']]
        machine['ssh_grant_people_count'] = len(set().union(*(by_source.get(id,set()) for id in members)))
