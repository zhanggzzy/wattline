import asyncio
from collections import defaultdict
from datetime import datetime, timedelta
import hashlib
import logging
import math
import sqlite3
import time
import uuid
from zlib import error as CompressionError
from zoneinfo import ZoneInfo

from .allocations import delete_task, read_allocation, read_tasks, save_batch, save_task
from .archive_analysis import ARCHIVE_ANALYSIS_IDLE_SECONDS, ArchiveAnalysis, archive_bounds
from .collector import CollectionError, Collector, cpu_percent
from .config import (
    DEFAULT_IDLE_MEMORY_TOLERANCE_MIB, DEFAULT_SSH_CONNECT_TIMEOUT, INHERITABLE_MACHINE_FIELDS, Machine, MachineSettings,
)
from .history_schema import IncompatibleSchema
from .groups import compute_key, group_history_data, storage_key, summarize_resources
from .history import DAY_MS, GPU_FIELDS, History, HistoryInUse, MAX_POINTS, WARM_HOURS, WARM_MS, downsample
from .machine_views import SCOPED_METRICS, SourceObservation, machine_resource_metrics, preferred_observation
from .network import interface_counters, throughput
from .resources import StorageAdapter, StorageObservation
from .managed_ssh import EnrollmentError, ManagedSSH, canonical_host
from .schedule import read_schedule, window
from .transport import PollingSSH, TransportError
from .ssh_grant_service import SSHGrants


log = logging.getLogger(__name__)
DEVICE_FIELDS = ('uuid', 'index', 'name', 'bus_id', 'memory_total_mib')
PROCESS_FIELDS = ('pid', 'type', 'name', 'uid', 'user', 'workload', 'used_memory_mib', 'started_at', 'elapsed_seconds')
ARCHIVE_ZONE = ZoneInfo('UTC')
PURGE_ERRORS = (OSError, sqlite3.Error, ValueError, KeyError, TypeError, EOFError, CompressionError)


def configuration_layer(override, scope, ids=(), *, inherited=None):
    if override is not None:
        return {'override':override, 'effective':override, 'source':{'scope':scope, 'ids':ids}}
    return {'override':None, 'effective':inherited['effective'] if inherited else None,
            'source':inherited['source'] if inherited else None}


def milliseconds():
    return time.time_ns() // 1000000


def archive_slots(now, zone=ARCHIVE_ZONE):
    local = datetime.fromtimestamp(now/1000, zone)
    slot = local.replace(hour=3, minute=0, second=0, microsecond=0)
    if slot > local:
        slot -= timedelta(days=1)
    return int(slot.timestamp()*1000), int((slot+timedelta(days=1)).timestamp()*1000)


async def wait_for_work(work):
    try:
        return await asyncio.shield(work)
    except asyncio.CancelledError:
        await asyncio.gather(work, return_exceptions=True)
        raise


async def offload(fn, *args):
    return await wait_for_work(asyncio.create_task(asyncio.to_thread(fn,*args)))


def has_usable_metrics(data):
    return any(data.get(field) is not None for field in ('cpu_count','memory','uptime_seconds','root_disk')) or bool(
        data.get('load_average') or data.get('gpus') or data.get('gpu_inventory_empty'))


def avg(values):
    return sum(values)/len(values) if values else None


def system_identity(raw):
    if not isinstance(raw, dict):
        return {}
    return {key:value.strip() for key in ('hostname','cpu_architecture','model')
            if isinstance(value := raw.get(key), str) and value.strip() and len(value) <= 160
            and all(char.isprintable() for char in value)}


def metrics_from(data, percent):
    memory = data.get('memory')
    if memory and 'used_bytes' not in memory:
        memory = dict(memory, used_bytes=memory['total_bytes']-memory['available_bytes'])
    devices = []
    for index, raw in enumerate(data.get('gpus', [])):
        gpu = {key:raw[key] for key in GPU_FIELDS if key in raw}
        # This hardware setting is used by the live overview. History keeps its existing field set.
        default_limit = raw.get('default_power_limit_w')
        if type(default_limit) in (int, float) and default_limit > 0 and math.isfinite(default_limit):
            gpu['default_power_limit_w'] = default_limit
        gpu['index'] = index
        gpu['processes'] = [{key:proc[key] for key in PROCESS_FIELDS if key in proc}
                            for proc in raw.get('processes', [])]
        devices.append(gpu)
    utilization = [gpu['utilization_percent'] for gpu in devices if gpu.get('utilization_percent') is not None]
    complete = bool(data.get('gpu_inventory_complete'))
    watts = [gpu['power_w'] for gpu in devices if gpu.get('power_w') is not None]
    power_modes = {gpu.get('power_kind') for gpu in devices}
    total_power = sum(watts) if devices and complete and len(watts) == len(devices) and len(power_modes) == 1 else None
    return {'scope':'container' if data.get('scope') == 'container' else 'host',
            'cpu_percent':percent, 'cpu_count':data.get('cpu_count'), 'load_average':data.get('load_average', []),
            'memory':memory, 'memory_percent':100*memory['used_bytes']/memory['total_bytes']
            if memory and memory['total_bytes'] else None,
            'root_disk':data.get('root_disk'), 'uptime_seconds':data.get('uptime_seconds'),
            'system_identity':system_identity(data.get('system_identity')),
            'driver_version':data.get('driver_version'), 'gpu_inventory_complete':complete,
            **({'gpu_inventory_empty':True} if data.get('gpu_inventory_empty') else {}),
            'gpu_percent':avg(utilization), 'gpu_util_count':len(utilization), 'gpu_power_w':total_power,
            'gpu_power_kind':next(iter(power_modes)) if total_power is not None else None,
            'gpu_generation':','.join(sorted(gpu['uuid'] for gpu in devices)),
            'gpus':devices}


class Monitor:
    def __init__(self, config, collector=None, clock=milliseconds, sleep=asyncio.sleep, monotonic=None,
                 *, storage_adapters: dict[str, StorageAdapter] | None = None):
        self.config = config
        self.archive_zone = ZoneInfo(config.archive_timezone)
        self.clock = clock
        self.sleep = sleep
        self.monotonic = monotonic or time.monotonic
        self.managed_ssh = collector.managed_ssh if isinstance(collector, Collector) else ManagedSSH(config.data_dir)
        self.collector = collector if collector is not None else Collector(config, managed_ssh=self.managed_ssh)
        self.managed_enrollments = set()
        self.history = History(config.data_dir, clock=clock)
        self.history_ok = False
        self.archive_ok = True
        self.slots = asyncio.Semaphore(config.concurrency)
        self.writer = asyncio.Lock()
        self.readers = asyncio.Semaphore(2)
        self.epoch = uuid.uuid4().hex
        self.machines = {machine.id:machine for machine in config.machines}
        self.registry_loaded = False
        self.settings_lock = asyncio.Lock()
        self.archive_lock = asyncio.Lock()
        self.archive_analyses = {}
        self.samplers = {}
        self.archive_task = None
        self.removal_task = None
        self.pending_removals = set()
        self.latest = {}
        self.aliases = {}
        self.people = {}
        self.machine_assignees = {}
        self.shared_users = set()
        self.storage = {}
        self.rooms = {}
        self.clusters = {}
        self.locations = {}
        self.global_idle_override = None
        self.ssh_poll_reuse_override = None
        self.configuration_revision = uuid.uuid4().hex
        self.polling_ssh = {}
        self.resource_order = {}
        self.storage_adapters = dict(storage_adapters or {})
        self.storage_latest = {}
        self.storage_last_seen = {}
        self.storage_samplers = {}
        self.freshness_task = None
        self.ssh_pins = {}
        self.machine_order = {}
        self.scopes = {}
        self.source_observations = {}
        self.inventory = {}
        self.inventory_complete = {}
        self.last_seen = {}
        self.cpu_baseline = {}
        self.network_baseline = {}
        self.ssh_grants = SSHGrants(self)

    @property
    def tasks(self):
        return [*self.samplers.values(), *self.storage_samplers.values(),
                *(task for task in (self.archive_task,self.removal_task,self.freshness_task,self.ssh_grants.worker) if task)]

    async def load_registry(self):
        aliases = await self.write(self.history.prepare)
        removed, pending = await self.write(self.history.removal_state)
        machines = {machine.id:machine for machine in self.config.machines if machine.history_key not in removed}
        identities = {machine.history_key:machine.id for machine in machines.values()}
        for identity, registration, settings in await self.write(self.history.machine_settings):
            if registration is not None:
                machine = Machine.model_validate_json(registration)
                # The old registration API serialized its implicit zero and had no tolerance input.
                if machine.idle_memory_tolerance_mib == 0:
                    machine = Machine.model_validate(machine.model_dump(
                        exclude_unset=True, exclude={'idle_memory_tolerance_mib'}))
                if machine.id in machines or identity in identities or identity != machine.history_key:
                    raise ValueError('监控登记与配置文件中的机器身份冲突')
                machines[machine.id] = machine
                identities[identity] = machine.id
            if identity in identities:
                id = identities[identity]
                parsed = MachineSettings.model_validate_json(settings)
                machines[id] = self.with_settings(machines[id], parsed)
        people, assignees = await self.write(self.history.people_and_assignees)
        pins = await self.write(self.history.ssh_pins)
        order = await self.write(self.history.machine_order)
        host_keys = defaultdict(list)
        for machine in machines.values():
            host_keys[machine.expected_host_id].append(pins.get(machine.history_key))
            last, cards, scope, complete = await self.write(
                self.history.inventory, machine.history_key, self.clock(), machine.target_os == 'windows')
            self.last_seen[machine.id] = last
            self.scopes[machine.id] = scope
            self.set_inventory(machine, cards, complete=complete)
        if any(len(keys) > 1 and (None in keys or len(set(keys)) != len(keys)) for keys in host_keys.values()):
            raise ValueError('重复的 machine-id 缺少可区分的 SSH 主机密钥')
        self.aliases = aliases
        self.people = people
        self.machine_assignees = assignees
        self.shared_users, self.storage = await self.write(self.history.load_resources)
        self.storage_last_seen = await self.write(self.history.storage_success_times, self.clock())
        self.rooms, self.clusters, self.locations, self.resource_order = await self.write(self.history.load_groups)
        self.global_idle_override, self.ssh_poll_reuse_override = await self.write(self.history.global_configuration)
        self.ssh_pins = pins
        linux_keys = [node.history_key for node in machines.values() if node.target_os == 'linux']
        evidence = await self.write(self.history.source_observations, linux_keys, self.clock())
        self.source_observations = {node.id:evidence[node.history_key] for node in machines.values()
                                    if node.target_os == 'linux' and node.history_key in evidence}
        self.scopes.update({id:value.scope for id,value in self.source_observations.items()})
        self.machine_order = order
        self.machines = machines
        await self.reconcile_alerts()
        self.pending_removals = pending
        self.schedule_removal_retry()
        await self.ssh_grants.start()
        self.registry_loaded = self.history_ok = True
        for machine in machines.values():
            self.start_sampler(machine)
        for id in self.storage:
            self.start_storage_sampler(id)

    async def start(self):
        try:
            await self.managed_ssh.initialize()
        except (OSError, ValueError, asyncio.TimeoutError, TransportError):
            log.warning('Managed SSH unavailable: check the dedicated key pair and host trust in the data directory')
        try:
            await self.load_registry()
        except IncompatibleSchema:
            raise
        except (OSError, sqlite3.Error) as error:
            self.storage_failure(error)
        self.archive_task = asyncio.create_task(self.archive(), name='history:archive')
        self.freshness_task = asyncio.create_task(self.check_freshness(), name='alerts:freshness')

    def start_sampler(self, machine):
        if machine.enabled:
            self.samplers[machine.id] = asyncio.create_task(self.run(machine), name='sample:'+machine.id)

    async def stop_sampler(self, id):
        task = self.samplers.pop(id, None)
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def restart_sampler(self, machine):
        await self.stop_sampler(machine.id)
        self.latest.pop(machine.id, None)
        self.cpu_baseline.pop(machine.id, None)
        self.network_baseline.pop(machine.id, None)
        self.start_sampler(machine)

    async def close(self):
        jobs = tuple(self.archive_analyses.values())
        tasks = [*self.tasks, *(job.task for job in jobs)]
        for identity in tuple(self.archive_analyses):
            self.discard_archive_analysis(identity)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for job in jobs:
            async with job.read_lock:
                job.close()
        self.history.close()

    async def write(self, fn, *args):
        async with self.writer:
            return await offload(fn,*args)

    async def change_alias(self, id, alias):
        async with self.settings_lock:
            machine = self.machines[id]
            if not self.registry_loaded:
                raise OSError('机器配置暂不可读')

            async def save():
                await self.write(self.history.set_alias, machine.history_key, alias)
                self.set_alias(machine.history_key, alias)

            await wait_for_work(asyncio.create_task(save()))
        return {'id':machine.id,'alias':alias,'name':alias or self.default_name(machine)}

    async def remove(self, id):
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('机器配置暂不可读')
            machine = self.machines[id]

            async def save():
                async with self.archive_lock:
                    return await self.remove_machine(machine)

            return await wait_for_work(asyncio.create_task(save()))

    async def remove_machine(self, machine):
        identity = machine.history_key
        from_config = any(node.history_key == identity for node in self.config.machines)
        await self.stop_sampler(machine.id)
        try:
            await self.write(self.history.begin_machine_removal, identity, from_config, machine.id, self.clock())
        except (OSError, sqlite3.Error):
            self.start_sampler(machine)
            raise
        self.pending_removals.add(identity)
        self.machines.pop(machine.id)
        for selection in tuple(self.archive_analyses):
            source = selection[1] if isinstance(selection, tuple) and isinstance(selection[0], str) else selection
            if source == identity or isinstance(source, tuple) and any(key == identity for key,_ in source):
                self.discard_archive_analysis(selection)
        self.forget_resource(compute_key(identity))
        self.shared_users.discard(identity)
        for index in (self.ssh_pins,self.machine_order,self.aliases,self.machine_assignees):
            index.pop(identity, None)
        for index in (self.latest,self.scopes,self.source_observations,self.inventory,self.inventory_complete,
                      self.last_seen,self.cpu_baseline,self.network_baseline):
            index.pop(machine.id, None)
        try:
            await self.ssh_grants.sync()
        except (OSError, sqlite3.Error) as error:
            self.storage_failure(error)
        await self.clean_removed_archives(identity)
        self.schedule_removal_retry()
        return {'id':machine.id,'cleanup_pending':identity in self.pending_removals}

    async def clean_removed_archives(self, identity):
        try:
            archives = await offload(self.history.purge_machine_archives, identity)
            await self.write(self.history.finish_machine_removal, identity, archives)
        except PURGE_ERRORS as error:
            log.warning('已移除节点的冷归档清理待重试 (%s)', type(error).__name__)
        else:
            self.pending_removals.discard(identity)

    def schedule_removal_retry(self):
        if self.pending_removals and (self.removal_task is None or self.removal_task.done()):
            self.removal_task = asyncio.create_task(self.retry_removals(), name='history:remove')

    async def retry_removals(self):
        while self.pending_removals:
            await self.sleep(30)
            async with self.archive_lock:
                for identity in tuple(self.pending_removals):
                    await self.clean_removed_archives(identity)

    async def reorder(self, ids):
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('机器配置暂不可读')
            roster = self.machine_roster()
            displayed = ids
            if len(ids) == len(roster) and set(ids) == roster.keys():
                ids = [node.id for id in ids for node in roster[id]]
            if len(ids) != len(self.machines) or set(ids) != self.machines.keys():
                raise CollectionError('conflict', '机器清单已变化，请刷新后重试排序')
            if self.resource_order:
                replacements = iter(ids)
                combined = [next(replacements) if id in self.machines else id for id in self.ordered_resource_ids()]
                await self.persist_resource_order(combined, self.resource_keys())
                return {'machines':displayed}
            order = {self.machines[id].history_key:index for index,id in enumerate(ids)}

            async def save():
                await self.write(self.history.save_machine_order, order)
                self.machine_order = order

            await wait_for_work(asyncio.create_task(save()))
        return {'machines':displayed}

    def ordered_machines(self):
        return sorted(self.machines.values(), key=lambda node:self.machine_order.get(node.history_key, math.inf))

    def machine_roster(self):
        groups = defaultdict(list)
        for machine in self.ordered_machines():
            evidence = self.source_observations.get(machine.id)
            key = ('boot', evidence.boot) if evidence and evidence.boot else ('source', machine.id)
            groups[key].append(machine)
        roster = {}
        for sources in groups.values():
            if len(sources) > 1:
                sources.sort(key=lambda source: (self.source_observations[source.id].scope != 'host', source.id))
            roster[sources[0].id] = sources
        return roster

    def machine_sources(self, id):
        for sources in self.machine_roster().values():
            if any(source.id == id for source in sources):
                return sources
        raise KeyError(id)

    def history_sources(self, sources):
        return tuple((node.history_key, self.source_observations[node.id].boot if index else None)
                     for index,node in enumerate(sources))

    def history_selection(self, machine, source=None):
        sources = self.machine_sources(machine)
        if source is not None:
            sources = [node for node in sources if node.id == source]
            if not sources:
                raise KeyError(source)
        return sources

    def set_alias(self, identity, alias):
        if alias is None:
            self.aliases.pop(identity, None)
        else:
            self.aliases[identity] = alias

    def person_views(self, people):
        return [{'id': person, 'name': self.people[person]}
                for person in sorted(people, key=lambda person: self.people[person])]

    async def save_person(self, name, person=None):
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('机器配置暂不可读')
            if person is not None and person not in self.people:
                raise KeyError(person)
            if any(other != person and name == existing for other, existing in self.people.items()):
                raise CollectionError('conflict', 'person_name_taken')

            async def save():
                saved = await self.write(self.history.save_person, person, name)
                self.people[saved] = name
                return {'id': saved, 'name': name}

            return await wait_for_work(asyncio.create_task(save()))

    async def delete_person(self, person):
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('机器配置暂不可读')
            if person not in self.people:
                raise KeyError(person)
            references = self.person_references(person)
            if any(references.values()) or any(person in ids for ids in self.machine_assignees.values()):
                error = CollectionError('conflict', 'person_in_use')
                error.references = references
                raise error

            async def save():
                await self.write(self.history.delete_person, person)
                del self.people[person]

            await wait_for_work(asyncio.create_task(save()))

    def user_view(self, key):
        users = self.person_views(self.machine_assignees.get(key, ()))
        return {'assigned_users': users, 'assignment_mode': 'shared' if key in self.shared_users else
                'legacy' if len(users) > 1 else 'person' if users else 'unset'}

    def validate_people(self, people):
        if any(person not in self.people for person in people):
            raise CollectionError('conflict', 'person_missing')

    def set_users(self, key, people, shared):
        if people:
            self.machine_assignees[key] = people
        else:
            self.machine_assignees.pop(key, None)
        if shared:
            self.shared_users.add(key)
        else:
            self.shared_users.discard(key)

    async def configure_assignees(self, id, people, shared=False, *, storage=False, trusted=False):
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('机器配置暂不可读')
            target = self.storage[id] if storage else self.machines[id]
            key = id if storage else target.history_key
            self.validate_people(people)

            provision = None
            if not storage:
                if trusted:
                    await self.ssh_grants.sync()
                callback = self.ssh_grants.assignment_callback((id,), trusted)
                def provision(db, identity, previous, proposed):
                    return callback(db, id, identity, previous, proposed)

            async def save():
                grants = await self.write(self.history.save_assignees, key, people, shared, storage, provision)
                self.set_users(key, people, shared)
                result = self.storage_view(id, self.clock()) if storage else self.machine_view(target, self.clock())
                if grants:
                    if grants['jobs']:
                        self.ssh_grants.wake.set()
                    result['ssh_provisioning'] = grants
                return result

            return await wait_for_work(asyncio.create_task(save()))

    async def configure_storage(self, settings, id=None):
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('机器配置暂不可读')
            previous = self.storage[id] if id is not None else None
            id = id or 'storage-' + uuid.uuid4().hex
            if settings.adapter is not None and settings.adapter not in self.storage_adapters and (
                previous is None or settings.adapter != previous.adapter
            ):
                raise CollectionError('conflict', 'storage_adapter_unavailable')
            people = settings.assignment_ids
            assignment = (people, settings.shared) if previous is None or {
                'person_id','person_ids','shared'
            } & settings.model_fields_set else None
            self.validate_people(people)
            location = self.check_location(settings)
            restart = previous is None or (previous.enabled, previous.adapter, previous.storage_kind) != (
                settings.enabled, settings.adapter, settings.storage_kind)

            async def save():
                if restart:
                    await self.stop_storage_sampler(id)
                closure = None
                if not settings.enabled or settings.adapter is None:
                    closure = (self.clock(), 'disabled' if not settings.enabled else 'adapter_removed')
                try:
                    await self.write(self.history.save_storage, id, settings, assignment, closure, location)
                except (OSError, sqlite3.Error):
                    if restart and previous:
                        self.start_storage_sampler(id)
                    raise
                self.storage[id] = settings
                if location is not None:
                    self.set_location(storage_key(id), location)
                if assignment is not None:
                    self.set_users(id, *assignment)
                if restart:
                    self.storage_latest.pop(id, None)
                    self.start_storage_sampler(id)
                return self.storage_view(id, self.clock())

            return await wait_for_work(asyncio.create_task(save()))

    async def remove_storage(self, id):
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('机器配置暂不可读')
            self.storage[id]

            async def remove():
                await self.stop_storage_sampler(id)
                try:
                    await self.write(self.history.remove_storage, id, self.clock())
                except (OSError, sqlite3.Error):
                    self.start_storage_sampler(id)
                    raise
                del self.storage[id]
                self.forget_resource(storage_key(id))
                self.set_users(id, (), False)
                self.storage_latest.pop(id, None)
                self.storage_last_seen.pop(id, None)
                return {'id':id,'cleanup_pending':False}

            return await wait_for_work(asyncio.create_task(remove()))

    def start_storage_sampler(self, id):
        settings = self.storage[id]
        if settings.enabled and settings.adapter in self.storage_adapters:
            self.storage_samplers[id] = asyncio.create_task(self.sample_storage(id), name='storage:'+id)

    async def stop_storage_sampler(self, id):
        task = self.storage_samplers.pop(id, None)
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def sample_storage(self, id):
        interval = self.config.interval_seconds
        while True:
            settings = self.storage[id]
            at = self.clock()
            observation = None
            evidence = None
            try:
                async with self.slots:
                    result = await asyncio.wait_for(self.storage_adapters[settings.adapter](id, settings),
                                                    self.config.stale_seconds)
                observation = StorageObservation.model_validate(result)
                if not 0 <= self.clock()-observation.observed_at < self.config.stale_seconds*1000:
                    observation = None
                    raise ValueError('storage timestamp outside the collection interval')
                if observation.health in ('failed','degraded') or any(
                    pool.health in ('failed','degraded') for pool in observation.pools
                ):
                    evidence = 'storage_health'
                status = 'warning' if evidence else 'normal'
            except asyncio.TimeoutError:
                status, evidence = 'offline', 'storage_timeout'
            except (OSError, ValueError, TypeError):
                status, evidence = 'unknown', 'storage_observation_unavailable'
            if observation:
                self.storage_last_seen[id] = observation.observed_at
            cleared = {}
            if observation:
                cleared = {'offline': 'collection_resumed', 'collection': 'collection_resumed', 'stale': 'collection_resumed'}
                if observation.health == 'healthy' and all(pool.health == 'healthy' for pool in observation.pools):
                    cleared['storage_health'] = 'storage_health_confirmed'
            rule = {'offline':'offline', 'unknown':'collection', 'warning':'storage_health'}.get(status)
            event = (id, settings.storage_kind, settings.name, at,
                     {rule: ('warning', evidence)} if rule else {}, cleared, self.storage_last_seen.get(id))
            try:
                await self.write(self.history.append_storage, id, at, status, observation, event)
            except (OSError, sqlite3.Error) as error:
                self.storage_failure(error)
            self.storage_latest[id] = {'observed_at': observation.observed_at if observation else at, 'sample_at':at,
                                       'status': status, 'reason': evidence,
                                       'storage_observation': observation.model_dump() if observation else None}
            await self.sleep(max(0, interval-(self.clock()-at)/1000))

    def storage_view(self, id, now):
        settings = self.storage[id]
        result = dict(self.storage_latest.get(id, {}))
        status = ('disabled' if not settings.enabled else
                  'pending' if settings.adapter not in self.storage_adapters else result.get('status', 'waiting'))
        stale = round(self.config.stale_seconds*1000)
        if result.get('storage_observation') and now-result['observed_at'] >= stale:
            status = 'stale' if status in ('normal', 'warning') else status
        return {**result, **self.user_view(id), **self.group_links(storage_key(id)), 'id':id, 'name':settings.name, 'address':'',
                'hardware_kind':settings.storage_kind, 'storage_kind':settings.storage_kind,
                'enabled':settings.enabled, 'adapter':settings.adapter, 'status':status,
                'last_success_at':self.storage_last_seen.get(id), 'metrics':None, 'devices':[],
                'storage_observation':result.get('storage_observation') if status in ('normal','warning') else None}

    async def reconcile_alerts(self):
        active = {machine.id for machine in self.machines.values() if machine.enabled}
        active.update(id for id, settings in self.storage.items() if settings.enabled and settings.adapter is not None)
        await self.write(self.history.close_inactive_alerts, active, self.machines.keys() | self.storage.keys(), self.clock())

    def hardware_kind(self, machine):
        if machine.hardware_kind:
            return machine.hardware_kind
        if self.inventory.get(machine.id):
            return 'gpu'
        if not machine.require_gpu and 'gpu' not in machine.active_checks:
            return 'cpu'
        return 'unconfirmed'

    def compute_alert(self, machine, snapshot):
        kind = self.hardware_kind(machine)
        name = self.aliases.get(machine.history_key) or self.default_name(machine)
        at = snapshot['received_at']
        expires_at = snapshot['observed_at'] + snapshot.get('stale_ms', round(self.config.stale_seconds*1000))
        triggered = {}
        cleared = {}
        if snapshot['metrics'] is None:
            severity = 'critical' if snapshot['status'] == 'offline' else 'warning'
            triggered['collection'] = (severity, snapshot['reason'])
        elif at >= expires_at:
            at = expires_at
            triggered['collection'] = ('warning', 'sample_stale')
        else:
            cleared = dict.fromkeys(('collection', 'offline', 'stale'), 'collection_resumed')
        return machine.id, kind, name, at, triggered, cleared, self.last_seen.get(machine.id)

    async def check_freshness(self):
        while True:
            await self.sleep(min(5, self.config.stale_seconds))
            if not self.registry_loaded or not self.history_ok:
                continue
            async with self.settings_lock:
                now = self.clock()
                stale_targets = [self.machine_view(machine, now) for machine in self.machines.values()]
                stale_targets.extend(self.storage_view(id, now) for id in self.storage)
                try:
                    for target in stale_targets:
                        if target['status'] != 'stale':
                            continue
                        # The first stale observation is the time at which freshness expired.
                        started = target['observed_at'] + target.get('stale_ms', round(self.config.stale_seconds*1000))
                        id = target['id']
                        storage = id in self.storage
                        key = id if storage else self.machines[id].history_key
                        rule = 'stale' if storage else 'collection'
                        event = (id, target['hardware_kind'], target['name'], started,
                                 {rule: ('warning','sample_stale')}, {}, target['last_success_at'])
                        await self.write(self.history.record_stale_alert, key, storage,
                                         target.get('sample_at', target['observed_at']), event)
                except (OSError, sqlite3.Error) as error:
                    self.storage_failure(error)

    @staticmethod
    def default_name(machine):
        return machine.name or machine.id

    @staticmethod
    def with_settings(machine, settings):
        values = settings.model_dump(exclude={'alias','room_id'})
        for field in {'ssh_connect_timeout_seconds', 'hardware_kind'} | INHERITABLE_MACHINE_FIELDS:
            if field not in settings.model_fields_set:
                values.pop(field)
        if values.get('hardware_kind', machine.hardware_kind) == 'cpu':
            values['checks'] = tuple(check for check in values['checks'] if check not in ('gpu','processes'))
        return machine.model_copy(update=values)

    def interval(self, machine):
        return machine.interval_seconds or self.config.interval_seconds

    def stale_seconds(self, machine):
        return max(self.config.stale_seconds, self.interval(machine) + self.config.probe_timeout(machine.connect_timeout))

    def check_registration(self, host, user):
        if len(self.machines) >= 128:
            raise CollectionError('conflict', '机器清单已达到 128 台上限')
        if any((machine.ssh_alias, machine.ssh_user) == (host, user) for machine in self.machines.values()):
            raise CollectionError('conflict', '这台机器已经登记，可在机器详情页修改配置')

    async def verify_disambiguation_key(self, host, user, timeout, machine_id, target_os, *, managed=False):
        try:
            async with self.slots:
                options = {'managed':True} if managed else {}
                observed = await self.collector.identify(host, user, timeout, canonical_key=True,
                                                         target_os=target_os, **options)
        except CollectionError as error:
            raise CollectionError('conflict', f'{host} 的 SSH 主机密钥暂时无法复核') from error
        if observed.machine_id != machine_id or not observed.ssh_host_key:
            raise CollectionError('conflict', f'{host} 缺少可区分的机器身份和 ED25519 SSH 主机密钥证据')
        return observed.ssh_host_key

    async def resolve_collision(self, request, identity):
        matches = [node for node in self.machines.values() if node.expected_host_id == identity.machine_id]
        if not matches:
            return None, {}
        if any(node.mode != 'ssh' for node in matches):
            raise CollectionError('conflict', 'machine-id 与已登记机器重复，缺少可区分的 SSH 主机密钥证据')
        new_key = identity.ssh_host_key
        if not new_key:
            new_key = await self.verify_disambiguation_key(
                request.host, request.ssh_user, request.ssh_connect_timeout_seconds, identity.machine_id, request.target_os)
        pins = {}
        for node in matches:
            key = self.ssh_pins.get(node.history_key)
            if key is None:
                key = await self.verify_disambiguation_key(
                    node.ssh_alias, node.ssh_user, node.connect_timeout, identity.machine_id, node.target_os,
                    managed=node.ssh_auth_mode == 'managed')
                pins[node.history_key] = key
            if key == new_key:
                raise CollectionError('conflict', f'这台机器已经登记为 {self.default_name(node)}，可在机器详情页修改配置')
        history_id = hashlib.sha256(f'{identity.machine_id}:{new_key}'.encode()).hexdigest()[:32]
        if history_id in {node.history_key for node in self.machines.values()}:
            raise CollectionError('conflict', '新机器的历史标识与已有记录冲突')
        pins[history_id] = new_key
        return history_id, pins

    async def register(self, request):
        if not self.registry_loaded:
            raise OSError('机器配置暂不可读')
        self.check_registration(request.host, request.ssh_user)
        async with self.slots:
            options = {'target_os':request.target_os} if request.target_os != 'linux' else {}
            identity = await self.collector.identify(
                request.host, request.ssh_user, request.ssh_connect_timeout_seconds, **options)
        if request.target_os == 'windows' and not identity.ssh_host_key:
            raise CollectionError('unknown', '无法核实 Windows 节点的 ED25519 SSH 主机密钥')
        settings = self.registration_settings(request)
        async with self.settings_lock:
            machine, pins = await self.prepare_registration(request, identity, settings)
            return await self.persist_registration(request, machine, settings, pins)

    def registration_settings(self, request):
        fields = set(MachineSettings.model_fields)
        values = request.model_dump(include=fields, exclude_unset=True)
        values.setdefault('interval_seconds', self.config.interval_seconds)
        return MachineSettings.model_validate(values)

    async def prepare_registration(self, request, identity, settings, *, managed=False):
        self.check_registration(request.host, request.ssh_user)
        self.validate_people(request.assignment_ids)
        self.check_location(settings)
        history_id, pins = await self.resolve_collision(request, identity)
        machine = Machine(id=uuid.uuid4().hex, name=request.host[:80], mode='ssh', ssh_alias=request.host,
                          ssh_user=request.ssh_user, target_os=request.target_os,
                          expected_host_id=identity.machine_id, history_id=history_id,
                          ssh_auth_mode='managed' if managed else 'external')
        if machine.history_key in self.pending_removals:
            raise CollectionError('conflict', '此节点的历史归档正在清理，完成后可重新登记')
        if request.target_os == 'windows':
            pins[machine.history_key] = identity.ssh_host_key
        return machine, pins

    async def persist_registration(self, request, machine, settings, pins):
        excluded = set(INHERITABLE_MACHINE_FIELDS)
        if machine.target_os == 'linux':
            excluded.add('target_os')
        if machine.ssh_auth_mode == 'external':
            excluded.add('ssh_auth_mode')
        registration = machine.model_dump_json(exclude=excluded)
        return await self.save_settings(machine, settings, registration=registration, pins=pins,
                                        assignment=(request.assignment_ids, request.shared))

    async def preflight_managed(self, request):
        if not self.registry_loaded:
            raise EnrollmentError('managed_ssh_unavailable', status=503)
        try:
            self.check_registration(request.host, request.ssh_user)
        except CollectionError as error:
            raise EnrollmentError('managed_ssh_conflict', status=409) from error
        async with self.slots:
            return await self.managed_ssh.preflight(request.host, request.ssh_user,
                                                    request.ssh_connect_timeout_seconds)

    async def register_managed(self, request):
        if not self.registry_loaded:
            raise EnrollmentError('managed_ssh_unavailable', status=503)
        host = canonical_host(request.host)
        if host in self.managed_enrollments:
            raise EnrollmentError('managed_ssh_conflict', status=409)
        settings = self.registration_settings(request)
        try:
            self.check_registration(request.host, request.ssh_user)
            self.validate_people(request.assignment_ids)
            self.check_location(settings)
        except CollectionError as error:
            raise EnrollmentError('managed_ssh_conflict', status=409) from error
        key = self.managed_ssh.consume(request.host_key_token, request.host, request.ssh_user, request.confirmed)
        self.managed_enrollments.add(host)
        installed = False
        try:
            with self.managed_ssh.request_pin(key) as home:
                async with self.slots:
                    await self.managed_ssh.install(home, key, request.ssh_user, request.password,
                                                   request.ssh_connect_timeout_seconds)
                    installed = True
                    identity = await self.verify_managed_sample(request, key, home / 'host-key', settings)
            async with self.settings_lock:
                return await wait_for_work(asyncio.create_task(
                    self.save_managed_registration(request, identity, settings, key)))
        except (OSError, ValueError) as error:
            raise EnrollmentError('managed_ssh_save' if installed else 'managed_ssh_unavailable',
                                  status=503, may_leave_key=installed) from error
        finally:
            self.managed_enrollments.discard(host)

    async def verify_managed_sample(self, request, key, trust, settings):
        timeout = request.ssh_connect_timeout_seconds
        transport = {'trust':trust, 'algorithms':key.algorithms}
        try:
            identity = await self.collector.identify(request.host, request.ssh_user, timeout,
                                                     managed=True, **transport)
        except CollectionError as error:
            code = 'managed_ssh_key_login' if error.status == 'offline' else 'managed_ssh_sample'
            raise EnrollmentError(code, status=502, may_leave_key=True) from error
        if identity.ssh_host_key != key.fingerprint:
            raise EnrollmentError('managed_ssh_key_login', status=502, may_leave_key=True)
        candidate = Machine(id='enrollment', mode='ssh', ssh_alias=request.host, ssh_user=request.ssh_user,
                            expected_host_id=identity.machine_id, ssh_auth_mode='managed')
        candidate = self.with_settings(candidate, settings)
        if not candidate.enabled or not candidate.active_checks:
            candidate = candidate.model_copy(update={'enabled':True, 'checks':('cpu', 'memory', 'system')})
        try:
            data = await self.collector(candidate, ssh_host_key=key.fingerprint, **transport)
        except CollectionError as error:
            raise EnrollmentError('managed_ssh_sample', status=502, may_leave_key=True) from error
        if data.get('host_id') != identity.machine_id or not data.get('boot_id') or not has_usable_metrics(data):
            raise EnrollmentError('managed_ssh_sample', status=502, may_leave_key=True)
        return identity

    async def save_managed_registration(self, request, identity, settings, key):
        try:
            machine, pins = await self.prepare_registration(request, identity, settings, managed=True)
            previous = self.managed_ssh.remember(key)
        except CollectionError as error:
            raise EnrollmentError('managed_ssh_conflict', status=409, may_leave_key=True) from error
        except EnrollmentError as error:
            raise EnrollmentError(error.code, status=error.status, may_leave_key=True) from error
        try:
            return await self.persist_registration(request, machine, settings, pins)
        except (OSError, sqlite3.Error, CollectionError) as error:
            local_trust_may_remain = False
            if previous is not None:
                try:
                    self.managed_ssh.replace_trust(previous)
                except OSError:
                    local_trust_may_remain = True
                    log.warning('Managed SSH enrollment failed and its local trust entry might remain')
            raise EnrollmentError('managed_ssh_save', status=503, may_leave_key=True,
                                  local_trust_may_remain=local_trust_may_remain) from error

    async def configure(self, id, settings):
        async with self.settings_lock:
            return await self.save_settings(self.machines[id], settings)

    async def save_settings(self, machine, settings, registration=None, pins=None, assignment=None):
        if not self.registry_loaded:
            raise OSError('机器配置暂不可读')
        selected = settings.configuration_cluster_id
        if selected is not None and selected not in self.cluster_overrides(compute_key(machine.history_key)):
            raise CollectionError('conflict', 'configuration_cluster_ineligible')

        async def save():
            updated = self.with_settings(machine, settings)
            identity = machine.history_key
            order = None
            if registration:
                machines = [*self.ordered_machines(), machine]
                order = {node.history_key:index for index,node in enumerate(machines)}
            persisted = settings.model_copy(update={'ssh_connect_timeout_seconds':updated.ssh_connect_timeout_seconds,
                                                    'hardware_kind':updated.hardware_kind})
            excluded = {'alias', 'room_id'} | (INHERITABLE_MACHINE_FIELDS - settings.model_fields_set)
            stored = persisted.model_dump_json(exclude=excluded)
            location = self.check_location(settings)
            restart = registration or (machine.enabled, machine.active_checks, self.interval(machine), machine.connect_timeout) != (
                updated.enabled, updated.active_checks, self.interval(updated), updated.connect_timeout
            )
            if restart and not registration:
                await self.stop_sampler(machine.id)
            closure = (machine.id, self.clock(), 'disabled') if not updated.enabled else None
            try:
                await self.write(self.history.save_machine, identity, registration, stored, settings.alias,
                                 pins or {}, order, assignment, closure, location, self.linked_room_keys(machine.id))
            except (OSError, sqlite3.Error):
                if restart and not registration:
                    self.start_sampler(machine)
                raise
            if assignment is not None:
                self.set_users(identity, *assignment)
            if location is not None:
                for key in (compute_key(identity),*self.linked_room_keys(machine.id)):
                    self.set_location(key,location)
            if pins:
                self.ssh_pins.update(pins)
                for existing in self.machines.values():
                    if existing.history_key in pins:
                        await self.restart_sampler(existing)
            self.set_alias(identity, settings.alias)
            if order is not None:
                self.machine_order = order
            self.machines[machine.id] = updated
            try:
                await self.ssh_grants.sync()
            except (OSError, sqlite3.Error) as error:
                self.storage_failure(error)
            if restart:
                await self.restart_sampler(updated)
            return self.machine_view(updated, self.clock())

        return await wait_for_work(asyncio.create_task(save()))

    def storage_failure(self, error):
        if self.history_ok or not getattr(self, 'history_error_reported', False):
            log.warning('监控指标库不可写 (%s)', type(error).__name__)
        self.history_ok = False
        self.history_error_reported = True

    def archive_selection(self, machine, source):
        sources = self.history_selection(machine, source)
        return self.history_sources(sources) if len(sources) > 1 else sources[0].history_key

    def reserve_archive_workspace(self, owner, recycle_idle):
        owned = [(key, job) for key, job in self.archive_analyses.items()
                 if isinstance(key, tuple) and key[0] == owner]
        if len(owned) < 2 and len(self.archive_analyses) < 8:
            return
        if recycle_idle:
            # Expiry is refreshed on reuse, so the earliest deadline is the least recently used.
            idle = [(key, job) for key, job in owned
                    if job.expiry is not None and job.status != 'preparing' and not job.read_lock.locked()]
            if idle:
                key, _ = min(idle, key=lambda item: item[1].expiry.when())
                self.discard_archive_analysis(key)
                return
        raise OSError('Too many archive workspaces')

    def archive_analysis(self, machine, *, start=False, source=None, owner=None, recycle_idle=False):
        identity = self.archive_selection(machine, source)
        if not self.registry_loaded:
            raise OSError('指标库暂不可读')
        key = (owner, identity) if owner is not None else identity
        job = self.archive_analyses.get(key)
        if start and (job is None or job.status in ('empty','failed')):
            if owner is not None and job is None:
                self.reserve_archive_workspace(owner, recycle_idle)
            self.discard_archive_analysis(key)
            job = self.archive_analyses[key] = ArchiveAnalysis()
            job.task = asyncio.create_task(self.prepare_archive_analysis(identity, key, job))
        if job is None:
            raise KeyError(machine)
        if start and job.status != 'preparing':
            self.keep_archive_analysis(key, job)
        return job.view(self.archive_zone)

    async def prepare_archive_analysis(self, identity, key, job):
        loop = asyncio.get_running_loop()

        def progress(percent):
            loop.call_soon_threadsafe(setattr, job, 'progress', percent)

        try:
            async with self.archive_lock:
                if job.stopped.is_set():
                    return
                await offload(job.prepare, self.history, identity, self.archive_zone, progress)
                job.status = 'ready' if job.workspace is not None else 'empty'
                job.progress = 100
        except asyncio.CancelledError:
            job.close()
            raise
        except (*PURGE_ERRORS, OverflowError) as error:
            job.status = 'failed'
            log.warning('监控归档分析未完成 (%s)', type(error).__name__)
        if self.archive_analyses.get(key) is job:
            self.keep_archive_analysis(key, job)

    def keep_archive_analysis(self, identity, job):
        if job.expiry is not None:
            job.expiry.cancel()
        job.expiry = asyncio.get_running_loop().call_later(
            ARCHIVE_ANALYSIS_IDLE_SECONDS, self.expire_archive_analysis, identity, job)

    def expire_archive_analysis(self, identity, job):
        if self.archive_analyses.get(identity) is job and not job.read_lock.locked():
            self.discard_archive_analysis(identity)

    def discard_archive_analysis(self, identity):
        job = self.archive_analyses.pop(identity, None)
        if job is not None:
            job.stopped.set()
            if job.expiry is not None:
                job.expiry.cancel()
            if not job.read_lock.locked():
                job.close()

    async def archive_analysis_series(self, machine, metric, first, last, *, source=None, scope=None,
                                      machine_view=False, owner=None):
        identity = self.archive_selection(machine, source)
        machine_view = machine_view and source is None and scope is None and metric in SCOPED_METRICS
        if not machine_view and scope is None and isinstance(identity, tuple) and metric in SCOPED_METRICS:
            canonical = next(node for node in self.machines.values() if node.history_key == identity[0][0])
            scope = self.source_observations[canonical.id].scope
        key = (owner, identity) if owner is not None else identity
        job = self.archive_analyses.get(key)
        if job is None or job.status != 'ready':
            raise KeyError(machine)
        start, end = archive_bounds(first, last, self.archive_zone)
        stale = round(self.config.stale_seconds * 1000)
        async with job.read_lock:
            if self.archive_analyses.get(key) is not job:
                raise KeyError(machine)
            try:
                result = await offload(job.series, metric, start, end, stale, scope, machine_view)
                if self.archive_analyses.get(key) is not job:
                    raise KeyError(machine)
                return result
            finally:
                if self.archive_analyses.get(key) is job:
                    self.keep_archive_analysis(key, job)
                else:
                    job.close()

    async def archive(self):
        while True:
            due, following = archive_slots(self.clock(), self.archive_zone)
            if not self.registry_loaded:
                await self.sleep(5)
                try:
                    await self.load_registry()
                except (OSError, sqlite3.Error) as error:
                    self.storage_failure(error)
                    continue
            if not self.history_ok:
                await self.sleep(60)
                continue
            try:
                async with self.archive_lock:
                    slot = await self.write(self.history.begin_archive, due)
                    if slot is not None:
                        while await self.write(self.history.pack, slot-DAY_MS):
                            await self.sleep(0)
                        cutoff = slot-WARM_MS
                        exported = await offload(self.history.export, cutoff)
                        await self.write(self.history.finish_archive, slot, cutoff, exported)
                        if exported:
                            log.info('冷归档完成：%s，%d 条主机样本，%d 条 GPU 样本',
                                     exported.filename, exported.hosts, exported.gpus)
                self.archive_ok = True
                if slot is not None and slot < due:
                    continue
                await self.sleep(max(1,(following-self.clock())/1000))
            except (OSError, sqlite3.Error, ValueError) as error:
                if self.archive_ok:
                    log.warning('监控历史归档未完成 (%s)', type(error).__name__)
                self.archive_ok = False
                await self.sleep(60)

    async def run(self, machine):
        polling_ssh = None
        if (machine.mode == 'ssh' and machine.target_os == 'linux'
                and machine.history_key not in self.ssh_pins
                and isinstance(self.collector, Collector) and self.collector.open_session is not None):
            self.polling_ssh[machine.id] = polling_ssh = PollingSSH(self.collector.open_session)
        try:
            await self.sample_machine(machine, polling_ssh)
        finally:
            if polling_ssh is not None:
                await polling_ssh.retire()
                self.polling_ssh.pop(machine.id)

    async def observe_scheduled(self, machine, polling_ssh):
        if polling_ssh is None:
            return await self.observe(machine)
        async with polling_ssh.sample_lock:
            if not self.ssh_poll_reuse_configuration()['effective']:
                await polling_ssh.close()
                return await self.observe(machine)
            await polling_ssh.expire()
            snapshot = await self.observe(machine, polling_ssh)
            if snapshot['metrics'] is None:
                await polling_ssh.close()
            return snapshot

    async def sample_machine(self, machine, polling_ssh):
        interval = self.interval(machine)
        epoch = uuid.uuid4().hex if machine.interval_seconds is not None else self.epoch
        next_due = self.monotonic()
        while True:
            await self.sleep(max(0, next_due-self.monotonic()))
            async with self.slots:
                machine = self.machines[machine.id]
                snapshot = await self.observe_scheduled(machine, polling_ssh)
            if self.can_publish_sample_metrics(machine):
                self.latest[machine.id] = snapshot
            # A superseded configuration may still supply display metrics, but
            # must not enter history where a tick can seed source evidence.
            if self.machines.get(machine.id) is machine:
                try:
                    if not self.history_ok:
                        await self.write(self.history.prepare)
                    await self.write(self.history.append, machine.history_key, epoch,
                                     dict(snapshot, alert_event=self.compute_alert(machine, snapshot)))
                    self.history_ok = True
                    self.history_error_reported = False
                except (OSError, sqlite3.Error, HistoryInUse) as error:
                    self.storage_failure(error)
            # Keep the per-machine cadence and skip missed slots instead of queueing retries.
            elapsed = self.monotonic()-next_due
            next_due += interval*(1+math.floor(max(0, elapsed)/interval))

    def can_publish_sample_metrics(self, machine):
        # Non-restarting settings edits keep the sampler. Removal and sampler
        # replacement revoke ownership before cancelling the old task.
        return (not self.registry_loaded or self.machines.get(machine.id) is machine
                or self.samplers.get(machine.id) is asyncio.current_task())

    def set_inventory(self, machine, devices, *, complete):
        if devices or complete is True:
            cards = {gpu['uuid']:{key:gpu.get(key) for key in DEVICE_FIELDS} for gpu in devices}
            if complete is False:
                for old in self.inventory.get(machine.id, []):
                    cards.setdefault(old['uuid'], old)
            self.inventory[machine.id] = list(cards.values())
        self.inventory_complete[machine.id] = complete

    async def observe(self, machine, polling_ssh=None):
        started = self.clock()
        snapshot = {'observed_at':started, 'source':machine.mode, 'metrics':None}
        configuration = self.machine_idle_configuration(machine)
        snapshot['sample_idle_memory_configuration'] = configuration
        probe = machine.model_copy(update={'idle_memory_tolerance_mib':configuration['effective']})
        stale = round(self.stale_seconds(machine)*1000)
        if stale != round(self.config.stale_seconds*1000):
            snapshot['stale_ms'] = stale
        try:
            key = self.ssh_pins.get(machine.history_key)
            kwargs = {'ssh_host_key':key} if key is not None else {}
            if polling_ssh is not None and key is None:
                kwargs['polling_ssh'] = polling_ssh
            data = await asyncio.wait_for(self.collector(probe, **kwargs), self.config.probe_timeout(machine.connect_timeout))
            if not self.can_publish_sample_metrics(machine):
                return dict(snapshot, status='unknown', received_at=self.clock())
            if data.get('host_id') != machine.expected_host_id or not data.get('boot_id'):
                raise CollectionError('unknown', '宿主身份或启动身份无法核实')
            scope = 'container' if data.get('scope') == 'container' else 'host'
            if machine.target_os == 'linux' and data.get('scope') in ('host', 'container'):
                observation = SourceObservation.from_sample(data['boot_id'], scope,
                                                            data.get('container_id'), started)
                if await self.ssh_grants.observe(machine, observation):
                    snapshot['source_observation'] = observation
                elif not self.can_publish_sample_metrics(machine):
                    return dict(snapshot, status='unknown', received_at=self.clock())
            if not self.registry_loaded or self.machines.get(machine.id) is machine:
                self.scopes[machine.id] = scope
            if not has_usable_metrics(data):
                if machine.target_os == 'windows' and 'gpu_inventory_complete' in data:
                    self.set_inventory(machine, [], complete=False)
                raise CollectionError('unknown', '；'.join(data.get('warnings', [])) or '已选巡检项目暂无可读指标')
            boot, counters = data['boot_id'], data.get('cpu_ticks')
            container_cpu = data.get('container_cpu')
            cpu_identity = (scope,data.get('cpu_count'))
            if container_cpu:
                cpu_identity += (container_cpu['group'],)
                counters = container_cpu['observed_ns'], container_cpu['usage_ns']
            baseline = self.cpu_baseline.get(machine.id)
            percent = None
            if machine.target_os == 'windows':
                percent = data.get('cpu_percent')
            elif baseline:
                last_boot, last_at, last_cpu, previous = baseline
                if boot == last_boot and 0 < started-last_at <= stale and last_cpu == cpu_identity:
                    if container_cpu and previous:
                        elapsed, used = (after-before for before, after in zip(previous, counters))
                        if elapsed > 0 and used >= 0:
                            percent = 100*used/elapsed/container_cpu['capacity']
                    else:
                        percent = cpu_percent(previous, counters)
            metrics = metrics_from(data, percent)
            network = interface_counters(data.get('network_counters')) if (
                machine.target_os == 'linux' and scope == 'host' and 'system' in machine.active_checks
            ) else None
            previous_network = self.network_baseline.pop(machine.id, None)
            if network is not None:
                if previous_network:
                    last_boot, last_at, previous = previous_network
                    if last_boot == boot and 0 < started-last_at <= stale:
                        metrics['network_throughput'] = throughput(previous, network, stale)
                self.network_baseline[machine.id] = (boot, started, network)
            warnings = data.get('warnings', [])
            source_at = data.get('source_observed_at')
            snapshot.update(status='warning' if warnings else 'normal', warnings=warnings, boot=boot,
                            source_at=round(source_at*1000) if source_at is not None else None, metrics=metrics)
            self.cpu_baseline[machine.id] = boot, started, cpu_identity, counters
            self.last_seen[machine.id] = started
            self.set_inventory(machine, metrics['gpus'], complete=metrics['gpu_inventory_complete'])
        except asyncio.TimeoutError:
            snapshot.update(status='offline', reason='采集超过单机时限')
        except CollectionError as error:
            snapshot.update(status=error.status, reason=str(error))
        except (KeyError, ValueError, TypeError, AttributeError, ArithmeticError) as error:
            log.warning('机器 %s 返回不可用的采集字段 (%s)', machine.id, type(error).__name__)
            snapshot.update(status='unknown', reason='采集字段格式不可用')
        if snapshot['metrics'] is None and self.can_publish_sample_metrics(machine):
            self.cpu_baseline.pop(machine.id, None)
            self.network_baseline.pop(machine.id, None)
        snapshot['received_at'] = self.clock()
        return snapshot

    def machine_view(self, machine, now):
        result = self.latest.get(machine.id) or {}
        view = {key:result[key] for key in ('status','reason','warnings','observed_at','received_at','metrics',
                                           'sample_idle_memory_configuration') if key in result}
        configuration = self.machine_idle_configuration(machine)
        default_name = self.default_name(machine)
        alias = self.aliases.get(machine.history_key)
        stale = round(self.stale_seconds(machine)*1000)
        view.update(id=machine.id, name=alias or default_name, alias=alias, default_name=default_name,
                    **self.user_view(machine.history_key), **self.group_links(compute_key(machine.history_key)), hardware_kind=self.hardware_kind(machine),
                    configured_hardware_kind=machine.hardware_kind,
                    scope=(view.get('metrics') or {}).get('scope', self.scopes.get(machine.id)), address=machine.display_address,
                    machine_description=machine.machine_description,
                    connection_address=machine.address or machine.ssh_alias or machine.display_address,
                    mode=machine.mode, target_os=machine.target_os, ssh_auth_mode=machine.ssh_auth_mode,
                    require_gpu=machine.hardware_kind != 'cpu' and
                    (machine.require_gpu or 'gpu' in machine.active_checks or bool(self.inventory.get(machine.id))),
                    expected_gpu_count=machine.expected_gpu_count if machine.hardware_kind != 'cpu' else None, gpu_inventory_complete=self.inventory_complete.get(machine.id),
                    last_success_at=self.last_seen.get(machine.id), devices=self.inventory.get(machine.id, []),
                    enabled=machine.enabled, checks=machine.active_checks, interval_seconds=self.interval(machine),
                    ssh_connect_timeout_seconds=machine.connect_timeout,
                    idle_memory_tolerance_mib=configuration['effective'], idle_memory_configuration=configuration,
                    stale_ms=stale, metrics=view.get('metrics'))
        if not machine.enabled:
            view.update(status='disabled', metrics=None, reason=None, warnings=[])
        elif not result:
            view['status'] = 'waiting'
        elif result['metrics'] is not None and now-result['observed_at'] >= stale:
            view.update(status='stale', reason='有效样本超过时限，等待新采样', metrics=None, warnings=[])
        return view

    def projected_machine_view(self, sources, now):
        rows = [self.machine_view(source, now) for source in sources]
        primary = rows[0]
        chosen = preferred_observation(rows)
        view = dict(primary)
        view.update({key:chosen.get(key) for key in (
            'scope','status','reason','warnings','metrics','observed_at','received_at',
            'devices','gpu_inventory_complete','sample_idle_memory_configuration',
        )})
        view['last_success_at'] = max((row['last_success_at'] for row in rows
                                       if row['last_success_at'] is not None), default=None)
        view['enabled'] = any(row['enabled'] for row in rows)
        if view['enabled'] and view['status'] == 'disabled':
            view['status'] = 'waiting'
        view['stale_ms'] = chosen['stale_ms']
        view['reading_source_id'] = chosen['id']
        view['reading_checks'] = chosen['checks']
        view['machine_metrics'] = machine_resource_metrics(rows)
        view['room_id'] = next((row['room_id'] for row in rows if row['room_id'] is not None), None)
        view['cluster_ids'] = list(dict.fromkeys(id for row in rows for id in row['cluster_ids']))
        expected = max((row['expected_gpu_count'] or 0 for row in rows), default=0)
        view['expected_gpu_count'] = expected or None
        view['require_gpu'] = any(row['require_gpu'] for row in rows)
        if view['configured_hardware_kind'] is None:
            view['hardware_kind'] = 'gpu' if any(row['hardware_kind'] == 'gpu' for row in rows) else chosen['hardware_kind']
        if len(rows) > 1:
            view['_gpu_sources'] = rows
        view['sources'] = []
        for row in rows:
            evidence = self.source_observations.get(row['id'])
            source = {key:value for key,value in row.items() if key not in (
                'metrics','devices','warnings',
            )}
            view['sources'].append(dict(source, container_id=evidence.container_id if evidence else None,
                                        has_sample=row['metrics'] is not None))
        return view

    def resource_keys(self):
        return {**{machine.id:compute_key(machine.history_key) for machine in self.ordered_machines()},
                **{id:storage_key(id) for id in self.storage}}

    def ordered_resource_ids(self):
        keys = self.resource_keys()
        return sorted(keys, key=lambda id:self.resource_order.get(keys[id], math.inf))

    def group_links(self, key):
        return {'room_id':self.locations.get(key),
                'cluster_ids':[id for id, cluster in self.clusters.items() if key in cluster['keys']]}

    def global_idle_configuration(self):
        fallback = configuration_layer(DEFAULT_IDLE_MEMORY_TOLERANCE_MIB, 'default')
        return configuration_layer(self.global_idle_override, 'global', inherited=fallback)

    def ssh_poll_reuse_configuration(self):
        scope = 'file' if 'ssh_poll_reuse' in self.config.model_fields_set else 'default'
        fallback = configuration_layer(self.config.ssh_poll_reuse, scope)
        return configuration_layer(self.ssh_poll_reuse_override, 'global', inherited=fallback)

    def global_configuration_metadata(self):
        return {'ssh_poll_reuse_configuration':self.ssh_poll_reuse_configuration(),
                'configuration_revision':self.configuration_revision}

    def room_idle_configuration(self, id):
        override = self.rooms[id]['idle_memory_tolerance_mib'] if id else None
        return configuration_layer(override, 'room', (id,), inherited=self.global_idle_configuration())

    def cluster_overrides(self, key):
        return {id:cluster['idle_memory_tolerance_mib'] for id, cluster in self.clusters.items()
                if key in cluster['keys'] and cluster['idle_memory_tolerance_mib'] is not None}

    def machine_idle_configuration(self, machine):
        key = compute_key(machine.history_key)
        candidates = self.cluster_overrides(key)
        ids = tuple(sorted(candidates))
        values = set(candidates.values())
        selected = machine.configuration_cluster_id
        conflict = len(values) > 1 and selected not in candidates
        inherited = self.room_idle_configuration(self.locations.get(key))
        if len(values) == 1:
            inherited = configuration_layer(next(iter(values)), 'cluster', ids)
        elif len(values) > 1 and not conflict:
            inherited = configuration_layer(candidates[selected], 'cluster', (selected,))
        override = machine.idle_memory_tolerance_mib if 'idle_memory_tolerance_mib' in machine.model_fields_set else None
        return dict(configuration_layer(override, 'machine', (machine.id,), inherited=inherited),
                    cluster_candidates=[{'id':id, 'value':candidates[id]} for id in ids],
                    selected_cluster_id=selected, cluster_conflict=conflict,
                    invalid_cluster_selection=selected is not None and selected not in candidates)

    async def configure_global(self, settings):
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('registry_unavailable')
            if (settings.configuration_revision is not None
                    and settings.configuration_revision != self.configuration_revision):
                raise CollectionError('conflict', 'global_configuration_conflict')

            previous = {'idle_memory_tolerance_mib':self.global_idle_override,
                        'ssh_poll_reuse':self.ssh_poll_reuse_override}
            requested = settings.model_dump(exclude_unset=True, exclude={'configuration_revision'})
            changes = {field:value for field, value in requested.items() if value != previous[field]}

            async def save():
                if changes:
                    was_reusing = self.ssh_poll_reuse_configuration()['effective']
                    await self.write(self.history.save_global_configuration, changes)
                    saved = previous | changes
                    self.global_idle_override = saved['idle_memory_tolerance_mib']
                    self.ssh_poll_reuse_override = saved['ssh_poll_reuse']
                    self.configuration_revision = uuid.uuid4().hex
                    if was_reusing and not self.ssh_poll_reuse_configuration()['effective']:
                        await asyncio.gather(*(polling.retire() for polling in self.polling_ssh.values()))

                policy = self.global_idle_configuration()
                if 'ssh_poll_reuse' in requested or settings.configuration_revision is not None:
                    policy.update(self.global_configuration_metadata())
                return policy

            return await wait_for_work(asyncio.create_task(save()))

    def forget_resource(self, key):
        self.locations.pop(key, None)
        self.resource_order.pop(key, None)
        for cluster in self.clusters.values():
            cluster['keys'] = tuple(member for member in cluster['keys'] if member != key)

    def check_location(self, settings):
        if 'room_id' not in settings.model_fields_set:
            return None
        if settings.room_id is not None and settings.room_id not in self.rooms:
            raise CollectionError('conflict', 'room_missing')
        return settings

    def set_location(self, key, location):
        if location.room_id is None:
            self.locations.pop(key, None)
        else:
            self.locations[key] = location.room_id

    def group_views(self, views):
        by_room = defaultdict(list)
        by_cluster = defaultdict(list)
        for view in views.values():
            if room := view['room_id']:
                by_room[room].append(view)
            for id in view['cluster_ids']:
                by_cluster[id].append(view)
        rooms = []
        for id, room in self.rooms.items():
            members = by_room[id]
            owner = self.people.get(room['owner_id'])
            rooms.append({**room, 'owner':owner,'members':[node['id'] for node in members],
                          'idle_memory_configuration':self.room_idle_configuration(id),
                          'summary':summarize_resources(members)})
        clusters = []
        for id, cluster in self.clusters.items():
            members = by_cluster[id]
            room_counts = defaultdict(int)
            for node in members:
                room_counts[node['room_id']] += 1
            cluster_fields = {key:value for key,value in cluster.items() if key != 'keys'}
            clusters.append({**cluster_fields,'shared':bool(cluster['shared']),'person':self.people.get(cluster['person_id']),
                             'idle_memory_configuration':configuration_layer(cluster['idle_memory_tolerance_mib'],
                                                                             'cluster', (id,)),
                             'members':[node['id'] for node in members], 'summary':summarize_resources(members),
                             'rooms':[{'id':room,'count':count} for room,count in room_counts.items()]})
        return {'rooms':sorted(rooms,key=lambda group:group['name']),
                'clusters':sorted(clusters,key=lambda group:group['name'])}

    async def save_group(self, kind, body, id=None):
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('registry_unavailable')
            groups = self.rooms if kind == 'room' else self.clusters
            if id is not None and id not in groups:
                raise KeyError(id)
            if any(other != id and group['name'] == body.name for other, group in groups.items()):
                raise CollectionError('conflict','group_name_taken')
            person = body.owner_id if kind == 'room' else body.person_id
            if person is not None:
                self.validate_people((person,))
            id = id or uuid.uuid4().hex
            override = body.idle_memory_tolerance_mib
            if 'idle_memory_tolerance_mib' not in body.model_fields_set and id in groups:
                override = groups[id]['idle_memory_tolerance_mib']
            if kind == 'room':
                record = dict(id=id,name=body.name,location=body.location,owner_id=body.owner_id)
                operation = self.history.save_room
                args = (id,body)
            else:
                resources = self.resource_keys()
                if any(member not in resources for member in body.members):
                    raise CollectionError('conflict','group_member_missing')
                roster = self.machine_roster()
                existing = set(groups.get(id, {}).get('keys', ()))
                members = []
                for member in body.members:
                    keys = [resources[node.id] for node in roster.get(member, ())]
                    members.extend([key for key in keys if key in existing] or [resources[member]])
                members = tuple(dict.fromkeys(members))
                record = dict(id=id,name=body.name,person_id=body.person_id,shared=body.shared,keys=members)
                operation = self.history.save_cluster
                args = (id,body,members)
            record['idle_memory_tolerance_mib'] = override

            async def save():
                await self.write(operation,*args)
                groups[id] = record
                return {'id':id}

            return await wait_for_work(asyncio.create_task(save()))

    async def delete_group(self, kind, id):
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('registry_unavailable')
            groups = self.rooms if kind == 'room' else self.clusters
            if id not in groups:
                raise KeyError(id)

            async def delete():
                await self.write(self.history.delete_group, kind, id)
                del groups[id]
                if kind == 'room':
                    self.locations = {key:room for key,room in self.locations.items() if room != id}

            await wait_for_work(asyncio.create_task(delete()))

    def linked_room_keys(self, id):
        return tuple(compute_key(node.history_key) for node in self.machine_roster().get(id, ())[1:])

    async def place_resource(self, id, location):
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('registry_unavailable')
            self.check_location(location)
            key = self.resource_keys()[id]

            linked = self.linked_room_keys(id)
            async def save():
                await self.write(self.history.save_resource_location, key, location, linked)
                for member in (key,*linked):
                    self.set_location(member,location)
                return {'id':id,'room_id':location.room_id}

            return await wait_for_work(asyncio.create_task(save()))

    def person_references(self, person):
        views = {machine.history_key:self.aliases.get(machine.history_key) or self.default_name(machine)
                 for machine in self.machines.values()}
        views.update({id:settings.name for id,settings in self.storage.items()})
        return {'devices':[views[key] for key,ids in self.machine_assignees.items() if person in ids and key in views],
                'rooms':[room['name'] for room in self.rooms.values() if room['owner_id'] == person],
                'clusters':[cluster['name'] for cluster in self.clusters.values() if cluster['person_id'] == person]}

    async def reorder_resources(self, ids):
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('registry_unavailable')
            keys = self.resource_keys()
            displayed = ids
            roster = self.machine_roster()
            if len(ids) == len(roster) + len(self.storage) and set(ids) == roster.keys() | self.storage.keys():
                ids = [entry for id in ids for entry in ([node.id for node in roster[id]] if id in roster else [id])]
            if len(ids) != len(keys) or set(ids) != keys.keys():
                raise CollectionError('conflict','resource_list_changed')
            await self.persist_resource_order(ids, keys)
        return {'resources':displayed}

    async def persist_resource_order(self, ids, keys):
        order = {keys[id]:index for index,id in enumerate(ids)}
        machines = {self.machines[id].history_key:index
                    for index,id in enumerate(id for id in ids if id in self.machines)}

        async def save():
            await self.write(self.history.save_resource_order, order, machines)
            self.resource_order = order
            self.machine_order = machines

        await wait_for_work(asyncio.create_task(save()))

    def allocation_targets(self):
        return {**{id:tuple(compute_key(node.history_key) for node in nodes)
                   for id,nodes in self.machine_roster().items()},
                **{id:(storage_key(id),) for id in self.storage}}

    async def snapshot_with_revisions(self):
        async with self.settings_lock:
            data = self.snapshot()
            if self.registry_loaded:
                allocations = await offload(read_allocation,self.history,self.allocation_targets(),True)
                for row in (*data['machines'],*data['storage']):
                    record = allocations.get(row['id'])
                    if record:
                        row['resource_revision'] = record['resource_revision']
                        row['task_ids'] = record['task_ids']
                        row['task_labels'] = record.get('task_labels', [])
        return data

    async def change_task(self, id=None, body=None):
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('registry_unavailable')
            if body is None:
                return await self.write(delete_task,self.history,id,self.clock())
            return await self.write(save_task,self.history,id,body,self.clock())

    async def task_list(self):
        if not self.registry_loaded:
            raise OSError('registry_unavailable')
        return await offload(read_tasks,self.history)

    async def allocate(self, batch, *, trusted=False):
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('registry_unavailable')
            targets = self.allocation_targets()
            compute = [edit.id for edit in batch.edits
                       if targets.get(edit.id, ('',))[0].startswith('compute:')
                       and edit.model_fields_set & {'person_ids','shared'}]
            if compute and trusted:
                await self.ssh_grants.sync()
            provision = self.ssh_grants.assignment_callback(compute, trusted) if compute else None

            async def save():
                changed = await self.write(save_batch,self.history,targets,batch.edits,self.clock(),provision)
                if any(record.get('ssh_provisioning', {}).get('jobs') for record, _ in changed):
                    self.ssh_grants.wake.set()
                for _,sources in changed:
                    for key,record in sources:
                        self.set_users(key.split(':',1)[1],tuple(record['person_ids']),record['shared'])
                        if record['room_id'] is None:
                            self.locations.pop(key,None)
                        else:
                            self.locations[key] = record['room_id']
                        for id,cluster in self.clusters.items():
                            keys = cluster['keys']
                            if id in record['cluster_ids'] and key not in keys:
                                cluster['keys'] = (*keys,key)
                            elif id not in record['cluster_ids'] and key in keys:
                                cluster['keys'] = tuple(item for item in keys if item != key)
                return {'resources':[record for record,_ in changed]}

            return await wait_for_work(asyncio.create_task(save()))

    async def usage_schedule(self, period, start, end, first, last, week, room, cluster, person,
                             only_anomaly, include_storage, query):
        now = self.clock()
        boundaries = window(self.archive_zone,now,period,start,end,first,last,week)
        async with self.settings_lock:
            if not self.registry_loaded:
                raise OSError('registry_unavailable')
            selected = {}
            for sources in self.machine_roster().values():
                node = self.projected_machine_view(sources,now)
                selected[('compute',sources[0].history_key)] = (node,tuple(source.id for source in sources))
            if include_storage:
                for id in self.storage:
                    selected[('storage',id)] = (self.storage_view(id,now),(id,))
            selected = {key: (node,ids) for key,(node,ids) in selected.items()
                        if (room is None or room == node['room_id'])
                        and (cluster is None or cluster in node['cluster_ids'])
                        and query.casefold() in node['name'].casefold()}
            enabled, tracks = await offload(read_schedule,self.history,
                [(kind,id,ids) for (kind,id),(_,ids) in selected.items()],boundaries[0],boundaries[-1],now)
        rows = []
        for key,(node,_) in selected.items():
            track = tracks[key]
            if person is not None and not any(item['person_id'] == person for item in track['spans']):
                continue
            if only_anomaly and not track['anomalies']:
                continue
            rows.append({**{name:node.get(name) for name in ('id','name','room_id','cluster_ids','status','observed_at')},
                         'kind':key[0], **track})
        return {'from':boundaries[0], 'to':boundaries[-1], 'boundaries':boundaries,
                'as_of':now, 'archive_timezone':self.config.archive_timezone,
                'tracking_enabled_at':enabled, 'machines':rows}

    def snapshot(self):
        now = self.clock()
        roster = self.machine_roster()
        machines = [self.projected_machine_view(sources, now) for sources in roster.values()]
        storage = [self.storage_view(id, now) for id in self.storage]
        views = {node['id']:node for node in (*machines,*storage)}
        canonical = {source.id:id for id,sources in roster.items() for source in sources}
        ordered = dict.fromkeys(canonical.get(id,id) for id in self.ordered_resource_ids())
        groups = self.group_views(views)
        summary = summarize_resources(views.values(), overview=True)
        for view in machines:
            view.pop('_gpu_sources', None)
        return {'server_time':now, 'period_ms':round(self.config.interval_seconds*1000),
                'default_ssh_connect_timeout_seconds':DEFAULT_SSH_CONNECT_TIMEOUT,
                'stale_ms':round(self.config.stale_seconds*1000), 'history_writable':self.history_ok,
                'archive_ok':self.archive_ok, 'registry_loaded':self.registry_loaded,
                'removal_pending':len(self.pending_removals),
                'machine_history_hours':WARM_HOURS,
                'people':self.person_views(self.people),
                'storage':storage, 'groups':groups,
                'resource_order':list(ordered), 'summary':summary,
                'storage_adapters':sorted(self.storage_adapters),
                'idle_memory_configuration':self.global_idle_configuration(),
                **self.global_configuration_metadata(),
                'machines':machines}

    async def group_series(self, kind, selected, metric, *, machine_view=False):
        roster = self.rooms if kind == 'room' else self.clusters
        if any(id not in roster for id in selected):
            raise KeyError('group_missing')
        ids = selected or tuple(sorted(roster, key=lambda id:roster[id]['name'])[:6])
        now = self.clock()
        start = now-DAY_MS
        defaults = {
            compute_key(machine.history_key):{'scope':self.scopes.get(machine.id) or 'host',
                                              'expected_gpu_count':machine.expected_gpu_count if machine.hardware_kind != 'cpu' else None}
            for machine in self.machines.values()
        }
        defaults.update({storage_key(id):{'storage_kind':settings.storage_kind,
                                         'stale_ms':round(self.config.stale_seconds*1000)}
                         for id,settings in self.storage.items()})
        members = defaultdict(list)
        sources = {}
        boots = {}
        views = {}
        for id,nodes in self.machine_roster().items():
            view = self.projected_machine_view(nodes, now)
            key = compute_key(nodes[0].history_key)
            views[key] = view
            sources[key] = []
            for identity, boot in self.history_sources(nodes):
                source_key = compute_key(identity)
                sources[key].append(source_key)
                boots[source_key] = boot
        for id in self.storage:
            key = storage_key(id)
            sources[key] = [key]
            views[key] = self.group_links(key)
        for key,view in views.items():
            for id in view['cluster_ids'] if kind == 'cluster' else (view['room_id'],):
                members[id].append(key)
        groups = [{'id':id,'name':roster[id]['name'],'keys':members[id]} for id in ids]
        keys = {source for group in groups for key in group['keys'] for source in sources[key]}
        async with self.readers:
            def series():
                ticks = self.history.group_ticks(keys, start, now, boots) if keys else {}
                return group_history_data(groups, defaults, ticks, start, now, metric, sources,
                                          machine_view=machine_view)

            return await asyncio.to_thread(series)

    async def alert_events(self, active, limit, offset):
        async with self.readers:
            return await asyncio.to_thread(self.history.alert_events, active, limit, offset)

    async def alert_event(self, id):
        async with self.readers:
            return await asyncio.to_thread(self.history.alert_event, id)

    async def storage_series(self, id, hours, metric):
        now = self.clock()
        start = now-hours*3_600_000
        bucket = max(round(self.config.interval_seconds*1000), math.ceil((now-start)/MAX_POINTS))
        async with self.readers:
            ticks = await asyncio.to_thread(self.history.storage_history, id, start, now)
        stale = round(self.config.stale_seconds*1000)
        rows = []
        for tick in ticks:
            observation = tick['observation'] or {}
            capacity = observation.get('capacity')
            if metric == 'storage':
                value = 100*capacity['used_bytes']/capacity['total_bytes'] if capacity and capacity['total_bytes'] else None
            else:
                rate = observation.get(f"{metric.removeprefix('storage_')}_bytes_per_second")
                value = rate/(1024**2) if rate is not None else None
            rows.append((tick['observed_at'], observation.get('identity'), 'storage', value, None, stale))
        return {'from':start,'to':now,'bucket_ms':bucket,'keys':[metric],
                'points':downsample(rows, start, bucket, stale)}

    async def series(self, machine, gpu, metric, hours, *, source=None, scope=None, by_id=False, machine_view=False):
        now = self.clock()
        resource_metric = gpu is None and metric in SCOPED_METRICS
        scope = scope if resource_metric else None
        machine_view = resource_metric and source is None and scope is None and (machine_view or machine is None)
        period = self.config.interval_seconds
        projections = {}
        enabled = {}
        key = None
        if machine is not None:
            if by_id:
                sources = self.history_selection(machine, source)
                canonical = sources[0]
                key = canonical.history_key
                if not machine_view and scope is None and len(sources) > 1 and resource_metric:
                    scope = self.source_observations[canonical.id].scope
                projections[key] = self.history_sources(sources), scope
            else:
                key = machine
                canonical = next((node for node in self.machines.values() if node.history_key == key), None)
            if canonical is not None:
                period = min(period, self.interval(canonical))
        else:
            for id,sources in self.machine_roster().items():
                if not any(node.enabled for node in sources):
                    continue
                key_for_group = sources[0].history_key
                enabled[id] = key_for_group
                projections[key_for_group] = self.history_sources(sources), None
        async with self.readers:
            result = await asyncio.to_thread(self.history.series, enabled.values(), key, gpu, metric, hours, now,
                                             round(period*1000), round(self.config.stale_seconds*1000),
                                             projections=projections, machine_view=machine_view)
        if machine is None:
            result['machines'] = list(enabled)
        return result
