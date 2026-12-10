from ipaddress import ip_address
import logging
from pathlib import Path
import os
import stat
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .access import ServerAccess
from .feishu_config import FeishuSettings

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool, field_validator, model_validator

from .transport import DEFAULT_SSH_CONNECT_TIMEOUT, valid_ssh_destination
from .ssh_askpass import ASKPASS_MAX_BYTES


Check = Literal['gpu', 'processes', 'cpu', 'memory', 'system']
ComputeKind = Literal['cpu', 'gpu']
PersonId = Annotated[int, Field(strict=True, gt=0, le=2**53-1)]
TargetOS = Literal['linux', 'windows']
DEFAULT_CHECKS = ('gpu', 'processes', 'cpu', 'memory', 'system')
DEFAULT_IDLE_MEMORY_TOLERANCE_MIB = 256
SSH_USER = r'^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,63}$'
HOST_KEY = r'SHA256:[A-Za-z0-9+/]{43}'
MachineId = Annotated[str, Field(pattern=r'^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$')]
IdleMemoryTolerance = Annotated[float, Field(ge=0, allow_inf_nan=False, strict=True)]


class GlobalConfiguration(BaseModel):
    model_config = ConfigDict(extra='forbid')
    idle_memory_tolerance_mib: IdleMemoryTolerance | None = None
    ssh_poll_reuse: StrictBool | None = None
    configuration_revision: str | None = Field(default=None, pattern=r'^[a-f0-9]{32}$')

    @model_validator(mode='after')
    def validate_changes(self):
        if not self.model_fields_set & {'idle_memory_tolerance_mib', 'ssh_poll_reuse'}:
            raise ValueError('至少提供一项全局配置')
        return self


class AliasUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    alias: str | None = Field(max_length=80)

    @field_validator('alias')
    @classmethod
    def validate_alias(cls, value):
        if value and any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError('别名须为单行文字')
        return value or None


def validate_machine_description(value):
    if value and any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError('机器描述须为单行文字')
    return value or None


INHERITABLE_MACHINE_FIELDS = frozenset({'idle_memory_tolerance_mib', 'configuration_cluster_id', 'machine_description'})


class MachineSettings(AliasUpdate):
    alias: str | None = Field(default=None, max_length=80)
    machine_description: str | None = Field(default=None, max_length=128)
    _validate_description = field_validator('machine_description')(validate_machine_description)
    enabled: bool = True
    hardware_kind: ComputeKind | None = None
    room_id: MachineId | None = None
    checks: tuple[Check, ...] = Field(default=DEFAULT_CHECKS, max_length=len(DEFAULT_CHECKS))
    interval_seconds: float = Field(default=10, ge=1, le=300)
    ssh_connect_timeout_seconds: int = Field(default=DEFAULT_SSH_CONNECT_TIMEOUT, ge=1, le=60)
    idle_memory_tolerance_mib: IdleMemoryTolerance | None = None
    configuration_cluster_id: MachineId | None = None

    @model_validator(mode='before')
    @classmethod
    def default_cpu_checks(cls, values):
        if isinstance(values, dict) and values.get('hardware_kind') == 'cpu' and 'checks' not in values:
            return dict(values, checks=('cpu', 'memory', 'system'))
        return values

    @field_validator('checks')
    @classmethod
    def validate_checks(cls, checks):
        if len(set(checks)) != len(checks):
            raise ValueError('巡检项目不能重复')
        if 'processes' in checks and 'gpu' not in checks:
            raise ValueError('巡检 GPU 进程需要启用 GPU 指标')
        return checks

    @model_validator(mode='after')
    def validate_enabled_checks(self):
        if self.hardware_kind == 'cpu' and ('gpu' in self.checks or 'processes' in self.checks):
            raise ValueError('CPU 资源不能启用 GPU 巡检')
        if self.enabled and not self.checks:
            raise ValueError('启用巡检时至少选择一个巡检项目')
        return self


class MachineRegistration(MachineSettings):
    model_config = ConfigDict(hide_input_in_errors=True)

    host: str = Field(min_length=1, max_length=128)
    ssh_user: str | None = Field(default=None, pattern=SSH_USER)
    target_os: TargetOS = 'linux'
    person_id: PersonId | None = None
    person_ids: tuple[PersonId, ...] = ()
    shared: bool = False

    @model_validator(mode='after')
    def assignment_mode(self):
        if (self.person_id is not None and 'person_ids' in self.model_fields_set
                or self.shared and (self.person_id is not None or self.person_ids)
                or len(set(self.person_ids)) != len(self.person_ids)):
            raise ValueError('invalid_assignees')
        return self

    @property
    def assignment_ids(self):
        return (self.person_id,) if self.person_id is not None else self.person_ids

    @field_validator('host')
    @classmethod
    def validate_host(cls, value):
        if not valid_ssh_destination(value):
            raise ValueError('请输入 IP、主机名或已有 SSH 别名')
        return value


class ManagedHostPreflight(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, hide_input_in_errors=True)
    host: str = Field(min_length=1, max_length=128)
    ssh_user: str = Field(pattern=SSH_USER)
    ssh_connect_timeout_seconds: int = Field(default=DEFAULT_SSH_CONNECT_TIMEOUT, ge=1, le=60)

    @field_validator('host')
    @classmethod
    def valid_host(cls, value):
        if not valid_ssh_destination(value):
            raise ValueError('请输入有效的 IP 或主机名')
        return value


class ManagedMachineRegistration(MachineRegistration):
    model_config = ConfigDict(str_strip_whitespace=False, hide_input_in_errors=True)
    target_os: Literal['linux'] = 'linux'
    ssh_user: str = Field(pattern=SSH_USER)
    host_key_token: str = Field(pattern=r'^[A-Za-z0-9_-]{43}$')
    confirmed: StrictBool = False
    password: SecretStr = Field(exclude=True, repr=False)

    @field_validator('host', 'ssh_user', mode='before')
    @classmethod
    def clean_destination(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator('password')
    @classmethod
    def usable_password(cls, password):
        text = password.get_secret_value()
        if (not text or len(text) > ASKPASS_MAX_BYTES or len(text.encode('utf-8', errors='surrogatepass')) > ASKPASS_MAX_BYTES
                or any(char in '\x00\r\n' or 0xD800 <= ord(char) <= 0xDFFF for char in text)):
            raise ValueError('无效的一次性密码')
        return password


def normalize_person_name(value: str) -> str:
    if any(
        ord(char) < 32 or 0x7f <= ord(char) <= 0x9f or char in '\u2028\u2029'
        or 0xd800 <= ord(char) <= 0xdfff for char in value
    ):
        raise ValueError('使用者须为单行文字')
    return value.strip()


class PersonName(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=80)

    @field_validator('name', mode='before')
    @classmethod
    def normalize_name(cls, value):
        return normalize_person_name(value) if isinstance(value, str) else value


class MachineAssignees(BaseModel):
    model_config = ConfigDict(extra='forbid')
    person_ids: tuple[PersonId, ...]
    mode: Literal['person', 'shared', 'unset'] | None = None

    @model_validator(mode='after')
    def valid_mode(self):
        if self.mode is not None and bool(self.person_ids) != (self.mode == 'person'):
            raise ValueError('invalid_assignees')
        return self

    @field_validator('person_ids')
    @classmethod
    def unique_ids(cls, ids):
        if len(set(ids)) != len(ids):
            raise ValueError('使用者不能重复')
        return ids


class MachineOrder(BaseModel):
    model_config = ConfigDict(extra='forbid')
    machines: tuple[MachineId, ...] = Field(max_length=128)

    @field_validator('machines')
    @classmethod
    def unique_ids(cls, ids):
        if len(set(ids)) != len(ids):
            raise ValueError('机器排序不能包含重复的 ID')
        return ids


class MachineRemoval(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirm: Literal[True]


class Machine(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, str_strip_whitespace=True)

    id: MachineId
    name: str | None = Field(default=None, min_length=1, max_length=80)
    address: str | None = Field(default=None, min_length=1, max_length=128)
    machine_description: str | None = Field(default=None, max_length=128)
    _validate_description = field_validator('machine_description')(validate_machine_description)
    mode: Literal['local', 'ssh']
    target_os: TargetOS = 'linux'
    ssh_auth_mode: Literal['external', 'managed'] = 'external'
    hardware_kind: ComputeKind | None = None
    ssh_alias: str | None = None
    ssh_user: str | None = Field(default=None, pattern=SSH_USER)
    expected_host_id: str = Field(pattern=r'^[a-f0-9]{32}$')
    history_id: str | None = Field(default=None, pattern=r'^[a-f0-9]{32}$')
    enabled: bool = True
    checks: tuple[Check, ...] | None = None
    interval_seconds: float | None = Field(default=None, ge=1, le=300)
    ssh_connect_timeout_seconds: int = Field(default=DEFAULT_SSH_CONNECT_TIMEOUT, ge=1, le=60)
    require_gpu: bool = True
    expected_gpu_count: int | None = Field(default=None, ge=1, le=256)
    # Mirrors the host probe fallback, which runs as standalone source over SSH.
    idle_memory_tolerance_mib: float | None = Field(default=DEFAULT_IDLE_MEMORY_TOLERANCE_MIB,
                                                   ge=0, allow_inf_nan=False)
    configuration_cluster_id: MachineId | None = None
    host_proc: Path | None = None
    host_machine_id: Path | None = None

    @model_validator(mode='after')
    def validate_transport(self):
        if self.mode == 'ssh' and not valid_ssh_destination(self.ssh_alias):
            raise ValueError('SSH 节点需要现有 ssh_alias')
        if self.ssh_auth_mode == 'managed' and (self.mode != 'ssh' or self.target_os != 'linux' or not self.ssh_user):
            raise ValueError('自管 SSH 仅用于指定账号的 Linux SSH 节点')
        if self.mode == 'local' and (self.ssh_alias or self.ssh_user):
            raise ValueError('本机节点不能配置 SSH 连接参数')
        if self.target_os == 'windows' and (self.mode != 'ssh' or self.host_proc or self.host_machine_id):
            raise ValueError('Windows 节点须使用 SSH，且不能配置 Linux 宿主路径')
        if any(path and not path.is_absolute() for path in (self.host_proc, self.host_machine_id)):
            raise ValueError('宿主路径需要使用绝对路径')
        if not self.require_gpu and self.expected_gpu_count:
            raise ValueError('纯 CPU 节点不配置预期卡数')
        if self.checks is not None:
            MachineSettings(enabled=self.enabled, checks=self.checks, hardware_kind=self.hardware_kind)
        return self

    @property
    def active_checks(self):
        if self.checks is not None:
            return self.checks
        if self.hardware_kind == 'gpu' or (self.hardware_kind != 'cpu' and self.require_gpu):
            return DEFAULT_CHECKS
        return ('cpu', 'memory', 'system')

    @property
    def display_address(self):
        if self.address:
            return self.address
        if self.ssh_user:
            return f'{self.ssh_user}@{self.ssh_alias}'
        return self.ssh_alias or '本机'

    @property
    def connect_timeout(self):
        return self.ssh_connect_timeout_seconds if self.mode == 'ssh' else None

    @property
    def history_key(self):
        return self.history_id or self.expected_host_id


class Config(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, hide_input_in_errors=True)

    data_dir: Path
    machines: tuple[Machine, ...] = Field(default=(), max_length=128)
    bind_host: str | None = None
    port: int = Field(default=8090, ge=1024, le=65535)
    archive_timezone: str = 'UTC'
    interval_seconds: float = Field(default=10, ge=1, le=300)
    stale_seconds: float = Field(default=30, ge=2, le=900)
    timeout_seconds: float = Field(default=12, gt=0, le=120)
    gpu_timeout_seconds: float = Field(default=6, gt=0, le=60)
    ssh_poll_reuse: StrictBool = True
    concurrency: int = Field(default=4, ge=1, le=32)
    viewer_username: str = Field(default='monitor', pattern=r'^[a-zA-Z0-9_.-]{1,80}$')
    viewer_password_file: Path | None = None
    server: ServerAccess | None = None
    ssh_login_feeds: dict[MachineId, Path] = Field(default_factory=dict, max_length=128)
    ssh_login_window_seconds: int = Field(default=900, ge=60, le=3600)
    feishu: FeishuSettings = Field(default_factory=FeishuSettings)

    @field_validator('bind_host')
    @classmethod
    def validate_bind_host(cls, value):
        if value is not None:
            try:
                address = ip_address(value)
            except ValueError:
                raise ValueError('bind_host must be an IP literal') from None
            if '%' in value or address.is_multicast or value == '255.255.255.255':
                raise ValueError('bind_host must be a unicast or wildcard IP without a zone identifier')
            return address.compressed
        return None

    @property
    def listen_host(self):
        if self.server is not None:
            return '127.0.0.1'
        return self.bind_host or '0.0.0.0'

    @field_validator('archive_timezone')
    @classmethod
    def validate_archive_timezone(cls, name):
        try:
            ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError('归档时区须为有效的 IANA 时区名') from error
        return name

    def probe_timeout(self, connect_timeout):
        extra = max(0, (connect_timeout or DEFAULT_SSH_CONNECT_TIMEOUT) - DEFAULT_SSH_CONNECT_TIMEOUT)
        return self.timeout_seconds + extra

    @model_validator(mode='before')
    @classmethod
    def discard_legacy_ssh_grant_options(cls, values):
        obsolete = {'ssh_grants_enabled', 'ssh_grants_identity_file'}
        if isinstance(values, dict) and obsolete & values.keys():
            logging.getLogger(__name__).warning(
                'Ignoring deprecated SSH grant options; remove them and reverify migrated SSH targets')
            return {key: value for key, value in values.items() if key not in obsolete}
        return values

    @model_validator(mode='after')
    def validate_monitor(self):
        if self.server is not None and self.bind_host not in (None, '127.0.0.1'):
            raise ValueError('Private Tailnet server mode requires IPv4 loopback (127.0.0.1)')
        if self.server is not None and self.viewer_password_file is not None:
            raise ValueError('Local Basic authentication cannot be combined with private Tailnet server mode')
        if len({m.id for m in self.machines}) != len(self.machines):
            raise ValueError('机器 ID 不能重复')
        if len({m.history_key for m in self.machines}) != len(self.machines):
            raise ValueError('机器历史 ID 不能重复')
        if len({m.expected_host_id for m in self.machines}) != len(self.machines):
            raise ValueError('同一宿主只能登记一次')
        if self.stale_seconds <= max(self.interval_seconds, self.timeout_seconds):
            raise ValueError('过期时长须大于采集周期和单次超时')
        if self.gpu_timeout_seconds >= self.timeout_seconds:
            raise ValueError('GPU 查询超时须小于整机采集超时')
        return self

    @classmethod
    def read(cls, path):
        requested = Path(path)
        path = requested.resolve()
        with path.open('rb') as stream:
            value = cls.model_validate_json(stream.read())
            if value.feishu.webhook or value.feishu.bot:
                info = os.fstat(stream.fileno())
                if (requested.is_symlink() or not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
                        or info.st_uid not in (0, os.geteuid())):
                    raise ValueError('Feishu publication requires an owner-only regular startup JSON file')
        paths = {'data_dir':path.parent/value.data_dir}
        if value.viewer_password_file:
            paths['viewer_password_file'] = path.parent/value.viewer_password_file
        paths['ssh_login_feeds'] = {machine: path.parent/feed for machine,feed in value.ssh_login_feeds.items()}
        paths['feishu'] = value.feishu.resolve(path.parent)
        return value.model_copy(update=paths)
