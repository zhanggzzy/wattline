import asyncio
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys

from . import host_probe, windows
from .transport import (
    PUBLICKEY_AUTH, SSH_NO_MULTIPLEXING, SSH_POLL_SESSION_OPTIONS, TransportError, command, open_poll_session, ssh_command,
)
from .config import HOST_KEY
from .managed_ssh import EnrollmentError, HOST_KEY_TYPES, ManagedSSH, canonical_host


class CollectionError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class HostIdentity:
    machine_id: str
    ssh_host_key: str | None


def handshake_key(stderr, *, managed=False):
    # Remote stderr can only arrive after login. Read the client's handshake log.
    if managed:
        authenticated = PUBLICKEY_AUTH.search(stderr)
        if not authenticated:
            return None
        handshake = stderr[:authenticated.start()]
        kinds = rb'(?:' + b'|'.join(kind.encode() for kind in HOST_KEY_TYPES) + rb')'
    else:
        handshake, authenticated, _ = stderr.partition(b'Authenticated to ')
        if not authenticated:
            return None
        kinds = b'ssh-ed25519'
    match = re.search(rb'(?m)^debug1: Server host key: ' + kinds + rb' (' + HOST_KEY.encode() + rb')\r?$', handshake)
    return match[1].decode() if match else None


class Collector:
    """Run the Linux or Windows probe through its configured transport."""
    def __init__(self, config, run=command, *, open_session=None, managed_ssh=None):
        self.config = config
        self.managed_ssh = managed_ssh if managed_ssh is not None else ManagedSSH(config.data_dir)
        self.run = run
        self.open_session = open_session
        if open_session is None and run is command:
            self.open_session = open_poll_session
        self.script = Path(host_probe.__file__).read_text()

    def ssh(self, host, user, args, connect_timeout, *, inspect_key=False, canonical_key=False, target_os='linux',
            managed=False, trust=None, algorithms=None):
        remote = windows.COMMAND if target_os == 'windows' else ['python3', *args]
        argv = ssh_command(canonical_host(host) if managed else host, remote, connect_timeout=connect_timeout)
        if managed:
            try:
                argv[1:1] = self.managed_ssh.probe_options(trust, algorithms)
            except (OSError, EnrollmentError) as error:
                raise CollectionError('unknown', 'managed_ssh_unavailable') from error
            if user:
                argv[-2:-2] = ['-l', user]
            return argv
        argv[1:1] = ['-oPreferredAuthentications=publickey', '-oUpdateHostKeys=no', '-oPermitLocalCommand=no']
        if user:
            argv[1:1] = ['-l', user]
        if inspect_key or canonical_key or target_os == 'windows':
            argv[1:1] = ['-v', '-oFingerprintHash=sha256', *SSH_NO_MULTIPLEXING]
        if canonical_key:
            argv[1:1] = ['-oHostKeyAlgorithms=ssh-ed25519']
        return argv

    async def identify(self, host, user, connect_timeout, *, canonical_key=False, target_os='linux',
                       managed=False, trust=None, algorithms=None):
        canonical_key = canonical_key or target_os == 'windows'
        argv = self.ssh(host, user, ['-c', self.script, '--monitor-identity'], connect_timeout,
                        inspect_key=True, canonical_key=canonical_key, target_os=target_os,
                        managed=managed, trust=trust, algorithms=algorithms)
        options = {'mode':'ssh'}
        if target_os == 'windows':
            options['identity_only'] = True
        data, stderr = await self.probe(argv, options, connect_timeout, target_os)
        key = handshake_key(stderr, managed=managed)
        if managed and key is None:
            raise CollectionError('offline', 'managed_ssh_key_login')
        identity = data.get('host_id')
        if not isinstance(identity, str) or not re.fullmatch(r'[a-f0-9]{32}', identity) or not data.get('boot_id'):
            if target_os == 'windows':
                raise CollectionError('unknown', '无法核实 Windows 机器身份或启动时间')
            raise CollectionError('unknown', '无法核实 Linux 机器身份，请检查 machine-id 和读取权限')
        if target_os == 'windows' and key is None:
            raise CollectionError('unknown', '无法核实 Windows 节点的 ED25519 SSH 主机密钥')
        return HostIdentity(identity, key)

    async def probe(self, argv, options, connect_timeout, target_os='linux', *, polling_ssh=None):
        timeout = self.config.probe_timeout(connect_timeout)
        try:
            if polling_ssh is not None:
                code, result = await polling_ssh.request(argv, options, timeout)
                stderr = b''
            else:
                payload = json.dumps(options).encode()
                if target_os == 'windows':
                    payload = windows.SCRIPT + b'\n' + payload + b'\n'
                code, stdout, stderr = await self.run(argv, payload, timeout)
                if options['mode'] == 'ssh' and code == 255:
                    raise CollectionError('offline', 'SSH 连接失败，请确认工作台所在机器能通过公钥登录，且主机密钥已受信任')
                result = json.loads(stdout)
            if code and result.get('error') in ('宿主身份与固定配置不符', 'windows_identity_mismatch'):
                raise CollectionError('unknown', '宿主身份与固定配置不符')
            if code or not isinstance(result.get('data'), dict):
                raise CollectionError('unknown', '宿主探测未返回可用数据')
            return result['data'], stderr
        except (asyncio.TimeoutError, BrokenPipeError) as error:
            raise CollectionError('offline', '采集连接中断或超时') from error
        except (TransportError, OSError, TypeError, ValueError, AttributeError) as error:
            raise CollectionError('unknown', '无法运行探测或解析宿主响应') from error

    async def __call__(self, machine, *, ssh_host_key=None, polling_ssh=None, trust=None, algorithms=None):
        options = machine.model_dump(mode='json', exclude_none=True, include={
            'mode', 'expected_host_id', 'expected_gpu_count', 'host_proc', 'host_machine_id',
            'idle_memory_tolerance_mib',
        })
        options.update(gpu_timeout=self.config.gpu_timeout_seconds, checks=machine.active_checks,
                       monitor_container_resources=True)
        args = ['-c', self.script, '--monitor']
        timeout = machine.connect_timeout
        managed = machine.ssh_auth_mode == 'managed'
        if timeout is None or machine.target_os != 'linux' or ssh_host_key is not None:
            polling_ssh = None
        if polling_ssh is not None:
            # The watchdog on the target also covers an abandoned client or channel.
            args = ['-c', self.script, '--monitor-session', str(self.config.probe_timeout(timeout) + 1)]
        if timeout is not None:
            argv = self.ssh(machine.ssh_alias, machine.ssh_user, args, timeout,
                            canonical_key=ssh_host_key is not None, target_os=machine.target_os,
                            managed=managed, trust=trust, algorithms=algorithms)
            if machine.target_os == 'linux' and ssh_host_key is None:
                argv[-2:-2] = SSH_POLL_SESSION_OPTIONS if polling_ssh is not None else SSH_NO_MULTIPLEXING
        else:
            argv = [sys.executable, *args]
        data, stderr = await self.probe(argv, options, timeout, machine.target_os, polling_ssh=polling_ssh)
        observed_key = handshake_key(stderr, managed=managed) if polling_ssh is None else None
        if managed and polling_ssh is None and observed_key is None:
            raise CollectionError('offline', 'managed_ssh_key_login')
        if ssh_host_key is not None and observed_key != ssh_host_key:
            raise CollectionError('unknown', 'SSH 主机密钥指纹与登记记录不一致')
        if data.get('host_id') != machine.expected_host_id or not data.get('boot_id'):
            raise CollectionError('unknown', '无法核实固定宿主或启动身份')
        return windows.metrics(data, options) if machine.target_os == 'windows' else data


def cpu_percent(previous, current):
    if not previous or not current or len(previous) != 8 or len(current) != 8:
        return None
    deltas = [after - before for before, after in zip(previous, current)]
    total = sum(deltas)
    if min(deltas) < 0 or total <= 0:
        return None
    return round(100 * (total - deltas[3] - deltas[4]) / total, 2)
