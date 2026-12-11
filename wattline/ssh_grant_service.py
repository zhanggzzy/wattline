"""Integrates the grant store with Monitor's settings lock, writer and lifecycle."""
import asyncio
import logging
import sqlite3

from .managed_ssh import EnrollmentError, canonical_host
from .ssh_grants import GrantError, GrantStore, TargetInput, ed25519
from .ssh_grant_transport import grant_ssh


log = logging.getLogger(__name__)


class SSHGrants:
    def __init__(self, monitor):
        self.monitor = monitor
        self.store = GrantStore(monitor.history)
        self.worker = None
        self.last_projection = None
        self.dirty_projection = set()
        self.suspend_projection = set()
        self.wake = asyncio.Event()
        self.ssh = grant_ssh

    def projection(self):
        monitor = self.monitor
        states = {}
        for sources in monitor.machine_roster().values():
            primary = sources[0]
            members = sorted(s.id for s in sources)
            for source in sources:
                observation = monitor.source_observations.get(source.id)
                host = bool(source.mode == 'ssh' and source.target_os == 'linux'
                            and observation and observation.scope == 'host' and observation.boot)
                states[source.id] = (source.history_key, [primary.id, members, host, source.expected_host_id],
                                     host and primary.id == source.id and source.enabled)
        return states

    async def sync(self, observation=None):
        states = self.projection()
        # Boot can change without altering membership or eligibility.
        if observation is None and states == self.last_projection and not self.dirty_projection:
            return
        previous = self.last_projection or {}
        try:
            await self.monitor.write(self.store.sync_projection, states, observation,
                                     tuple(self.dirty_projection), tuple(self.suspend_projection))
        except (OSError, sqlite3.Error):
            # Even if a later valid observation restores the previous projection,
            # authorization has to cross an epoch after a failed persistence attempt.
            changed = {id for id in previous.keys() | states.keys() if previous.get(id) != states.get(id)}
            self.dirty_projection.update(changed)
            self.suspend_projection.update(id for id in changed if previous.get(id,(None,None,False))[2]
                                           and not states.get(id,(None,None,False))[2])
            raise
        self.dirty_projection.clear()
        self.suspend_projection.clear()
        self.last_projection = states
        self.wake.set()

    async def observe(self, machine, observation):
        monitor = self.monitor
        async with monitor.settings_lock:
            # The probe's original registration must still be current, even for
            # an identical replacement or a sample that does not change scope or boot.
            if monitor.machines.get(machine.id) is not machine:
                return False
            old = monitor.source_observations.get(machine.id)
            monitor.source_observations[machine.id] = observation
            if monitor.registry_loaded and (old is None or (old.boot, old.scope) != (observation.boot, observation.scope)):
                try:
                    await self.sync((machine.history_key, observation.boot, observation.scope,
                                     observation.container_id, observation.at))
                except (OSError, sqlite3.Error) as error:
                    # The in-memory change cannot go unnoticed by the worker. Its next
                    # authorization call must flush the new projection before dispatch.
                    monitor.storage_failure(error)
            return True

    async def start(self):
        await self.sync()
        await self.monitor.write(self.store.recover)
        self.worker = asyncio.create_task(self.run(), name='ssh-grants:dispatch')

    async def run(self):
        monitor = self.monitor
        while True:
            self.wake.clear()
            try:
                async with monitor.settings_lock:
                    await self.sync()
                    job = await monitor.write(self.store.begin)
                if job is not None:
                    if job:
                        await self.execute(job)
                    continue
            except (OSError, sqlite3.Error) as error:
                log.warning('SSH grant persistence unavailable (%s)', type(error).__name__)
            try:
                async with asyncio.timeout(1):
                    await self.wake.wait()
            except TimeoutError:
                pass

    async def execute(self, job):
        from .service import wait_for_work

        result, external = 'cancelled', False
        try:
            if await self.authorize_dispatch(job):
                result = 'possible'
                response = await self.ssh(self.monitor, job['target'], key=job['key'], marker=job['marker'])
                result, external = response['state'], response.get('external', False)
        except GrantError:
            # First-use verification never transmits a person key.
            result = 'failed'
        finally:
            # Transport cancellation reaps the child before this transaction. A lost
            # writer remains possibly active on the remote side.
            while True:
                try:
                    await wait_for_work(asyncio.create_task(
                        self.monitor.write(self.store.finish, job['job'], result, external)))
                    break
                except (OSError, sqlite3.Error) as error:
                    log.warning('SSH grant result could not be persisted (%s)', type(error).__name__)
                    if asyncio.current_task().cancelling():
                        raise
                    await asyncio.sleep(1)

    async def authorize_dispatch(self, job):
        monitor = self.monitor
        async with monitor.settings_lock:
            await self.sync()
            check = await monitor.write(self.store.dispatch_check, job['job'])
            if not check:
                return False
            source, epoch = check['source'], check['verify_epoch']
            target = job['target']
            endpoint = tuple(target[k] for k in ('host','port','account','host_key','host_fp'))
            if check['managed'] and self.managed_endpoint(source) != endpoint:
                raise GrantError('target_verification_required')
            if epoch is None:
                return True
        await self.verify_endpoint(endpoint)
        async with monitor.settings_lock:
            await self.sync()
            check = await monitor.write(self.store.dispatch_check, job['job'])
            if check is None:
                return False
            if self.managed_endpoint(source) != endpoint:
                raise GrantError('target_verification_required')
            if check['verify_epoch'] is not None:
                await monitor.write(self.store.set_target, source, endpoint, epoch)
                check = await monitor.write(self.store.dispatch_check, job['job'])
            return bool(check and check['verify_epoch'] is None)

    async def mutate(self, method, *args, target=False):
        async with self.monitor.settings_lock:
            if target:
                await self.sync()
            result = await self.monitor.write(method, *args)
            self.wake.set()
            return result

    def managed_endpoint(self, source):
        """Only use the actual managed collection destination and its established trust."""
        monitor = self.monitor
        machine = monitor.machines.get(source)
        if machine is None or machine.ssh_auth_mode != 'managed':
            return None
        host = canonical_host(machine.ssh_alias)
        try:
            key = monitor.managed_ssh.trusted_key(host)
            if key is not None and monitor.ssh_pins.get(machine.history_key, key.fingerprint) == key.fingerprint:
                return TargetInput(host=host, account=machine.ssh_user,
                                   host_key=f'{key.kind} {key.encoded}').endpoint()
        except (OSError, ValueError, EnrollmentError):
            return None
        return None

    def usage_projection(self):
        monitor = self.monitor
        return {node.history_key:(primary,monitor.aliases.get(nodes[0].history_key) or monitor.default_name(nodes[0]),
                                  nodes[0].history_key)
                for primary,nodes in monitor.machine_roster().items() for node in nodes}

    def assignment_callback(self, sources, trusted):
        monitor = self.monitor
        inputs = {}
        for source in sources:
            node = monitor.machines[source]
            name = monitor.aliases.get(node.history_key) or monitor.default_name(node)
            inputs[source] = (name, self.managed_endpoint(source) if trusted else None)

        def queue(db, source, identity, previous, proposed):
            name, endpoint = inputs[source]
            return self.store.assignment_saved(db,source,identity,previous,proposed,name,trusted,endpoint)
        return queue

    async def context(self, source):
        monitor = self.monitor
        async with monitor.settings_lock:
            await self.sync()
            result = await monitor.write(self.store.context, source)
            result['can_verify_on_assignment'] = (result['eligible'] and result['target'] is None
                                               and self.managed_endpoint(source) is not None)
            return result

    async def bind_target(self, source, endpoint):
        monitor = self.monitor
        async with monitor.settings_lock:
            await self.sync()
            epoch = await monitor.write(self.store.candidate_epoch, source)
        await self.verify_endpoint(endpoint)
        return await self.mutate(self.store.set_target, source, endpoint, epoch, target=True)

    async def verify_endpoint(self, endpoint):
        monitor = self.monitor
        try:
            monitor.managed_ssh.require_ready()
            _, fingerprint = ed25519(monitor.managed_ssh.public.read_text(encoding='ascii').strip())
        except (OSError, ValueError, EnrollmentError):
            raise GrantError('provisioning_unavailable',503) from None
        target = dict(zip(('host','port','account','host_key','host_fp'),endpoint,strict=True))
        evidence = await self.ssh(monitor,target,fingerprint=fingerprint,verify_endpoint=True)
        if evidence['state'] != 'observed' or not evidence.get('external') or evidence.get('platform'):
            raise GrantError('target_endpoint_unavailable')

    async def verify(self, id, version):
        # The read is tied to a ledger version, not to the live target. Old
        # endpoints must be dialled using their own fixed host identity.
        monitor = self.monitor
        slot = await monitor.write(self.store.read_verification, id, version)
        evidence = await self.ssh(monitor, self.store.endpoint(slot), fingerprint=slot['fingerprint'])
        if evidence['state'] != 'observed':
            raise GrantError('remote_verification_unavailable')
        return await monitor.write(reconcile_evidence, self.store, id, version, evidence)


def reconcile_evidence(store, id, version, evidence):
    return store.reconcile(id, version, evidence=evidence)
