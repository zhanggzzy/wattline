"""Bounded subprocess and SSH transport for the monitoring probes."""
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from ipaddress import IPv6Address
import json
import os
import re
import shlex
import signal

from .host_probe import POLL_IDLE_SECONDS, POLL_REQUEST_LIMIT, POLL_RESPONSE_LIMIT


DEFAULT_SSH_CONNECT_TIMEOUT = 5
SSH_NO_MULTIPLEXING = ('-oControlMaster=no', '-oControlPath=none')
SSH_POLL_RENEW_SECONDS = 300
SSH_POLL_SESSION_OPTIONS = (
    *SSH_NO_MULTIPLEXING, '-oIgnoreUnknown=ForkAfterAuthentication', '-oForkAfterAuthentication=no',
    '-oForwardX11=no', '-oTunnel=no', '-oServerAliveInterval=10', '-oServerAliveCountMax=2',
)


class TransportError(Exception):
    pass


@asynccontextmanager
async def output_pipe(limit=65536):
    read_fd, write_fd = os.pipe()
    with os.fdopen(read_fd, 'rb', buffering=0) as source, os.fdopen(write_fd, 'wb', buffering=0) as sink:
        reader = asyncio.StreamReader(limit=limit)
        pipe, _ = await asyncio.get_running_loop().connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(reader), source)
        try:
            yield reader, sink
        finally:
            pipe.close()


# Both native and Compose use OpenSSH with a C locale for diagnostics.
def isolated_env():
    env = {key:os.environ[key] for key in ('PATH', 'HOME') if key in os.environ}
    return dict(env, LANG='C', LC_ALL='C')


def managed_command(argv):
    # Managed probes always start with this explicit isolated configuration.
    return tuple(argv[:3]) == ('ssh', '-F', '/dev/null')


PUBLICKEY_AUTH = re.compile(rb'(?m)^(?:Authenticated to [^\r\n]+using "publickey"\.|'
                            rb'debug1: Authentication succeeded \(publickey\)\.)')


async def start_command(argv, *, stdout, stderr, env=None):
    if env is None:
        env = isolated_env() if managed_command(argv) else {
            key:value for key,value in os.environ.items() if key in ('PATH','HOME','LANG','LC_ALL','SSH_AUTH_SOCK')}
    return await asyncio.create_subprocess_exec(*argv, stdin=asyncio.subprocess.PIPE,
        stdout=stdout, stderr=stderr, start_new_session=True, env=env)


def kill_command(process):
    if process.returncode is None:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def close_stdin(process):
    if process.stdin.transport.get_write_buffer_size():
        process.stdin.transport.abort()
    else:
        process.stdin.close()


async def command(argv, payload=b'', timeout=15, limit=1024*1024, *, env=None):
    async def read(stream):
        result = bytearray()
        while chunk := await stream.read(16384):
            result.extend(chunk)
            if len(result)>limit:
                raise TransportError('节点检查输出超过上限')
        return bytes(result)

    # Bound both output reads and the client wait. If an inherited writer
    # keeps a pipe open, the command times out and runs the cleanup below.
    async with output_pipe() as (stdout, out), output_pipe() as (stderr, err):
        process = await start_command(argv, stdout=out, stderr=err, **({'env':env} if env is not None else {}))
        out.close()
        err.close()

        async def io():
            process.stdin.write(payload)
            await process.stdin.drain()
            process.stdin.close()
            output, error = await asyncio.gather(read(stdout), read(stderr))
            return await process.wait(), output, error

        try:
            return await asyncio.wait_for(io(), timeout)
        finally:
            kill_command(process)
            close_stdin(process)
            await process.wait()


async def verify_poll_auth(stderr):
    remaining = 128 * 1024
    while remaining > 0:
        line = await stderr.readline()
        if not line:
            break
        if PUBLICKEY_AUTH.match(line):
            return
        if line.startswith((b'Authenticated to ', b'debug1: Authentication succeeded ')):
            break
        remaining -= len(line)
    raise TransportError('managed SSH did not authenticate with its public key')


async def discard_output(stderr):
    while await stderr.read(16384):
        pass


@asynccontextmanager
async def open_poll_session(argv):
    # A separate pipe keeps waiting for the SSH process independent of EOF or
    # backpressure from a stalled or oversized response.
    async with AsyncExitStack() as resources:
        stdout, out = await resources.enter_async_context(output_pipe(POLL_RESPONSE_LIMIT))
        managed = managed_command(argv)
        stderr, err = (await resources.enter_async_context(output_pipe()) if managed
                       else (None, asyncio.subprocess.DEVNULL))
        process = await start_command(argv, stdout=out, stderr=err)
        out.close()
        drain = None
        try:
            if managed:
                err.close()
                await verify_poll_auth(stderr)
                drain = asyncio.create_task(discard_output(stderr))
            yield process, stdout
        finally:
            if drain:
                drain.cancel()
                await asyncio.gather(drain, return_exceptions=True)
            close_stdin(process)
            try:
                await asyncio.wait_for(process.wait(), 1)
            except asyncio.TimeoutError:
                pass
            finally:
                kill_command(process)
                await process.wait()


class PollingSSH:
    """Own a foreground SSH process and a serial request stream for one sampler."""

    def __init__(self, open_session):
        self.open_session = open_session
        self.sample_lock = asyncio.Lock()
        self.resources = AsyncExitStack()
        self.process = None
        self.stdout = None
        self.renew_at = 0
        self.idle = None
        self.sequence = 0

    async def expire(self):
        process = self.process
        if process is not None and (
            process.returncode is not None or process.stdin.is_closing()
            or asyncio.get_running_loop().time() >= self.renew_at
        ):
            await self.close()

    async def request(self, argv, options, timeout):
        loop = asyncio.get_running_loop()
        if self.idle is not None:
            self.idle.cancel()
            self.idle = None
        async with asyncio.timeout(timeout):
            if self.process is None:
                self.process, self.stdout = await self.resources.enter_async_context(self.open_session(argv))
                self.renew_at = loop.time() + SSH_POLL_RENEW_SECONDS
                self.sequence = 0

            self.sequence += 1
            payload = json.dumps([self.sequence, options]).encode() + b'\n'
            if len(payload) > POLL_REQUEST_LIMIT:
                raise TransportError('节点检查请求超过上限')
            self.process.stdin.write(payload)
            await self.process.stdin.drain()
            code, result = await self.response()
        self.idle = loop.call_later(POLL_IDLE_SECONDS, self.process.stdin.close)
        return code, result

    async def response(self):
        try:
            frame = await self.stdout.readuntil(b'\n')
        except asyncio.IncompleteReadError as error:
            if not error.partial:
                raise BrokenPipeError('SSH polling session closed') from error
            raise TransportError('SSH 巡检响应不完整') from error
        except asyncio.LimitOverrunError as error:
            raise TransportError('节点检查输出超过上限') from error
        if len(frame) > POLL_RESPONSE_LIMIT:
            raise TransportError('节点检查输出超过上限')
        try:
            response = json.loads(frame)
        except (ValueError, RecursionError) as error:
            raise TransportError('无法解析 SSH 巡检响应') from error
        if (not isinstance(response, list) or len(response) != 3
                or type(response[0]) is not int or response[0] != self.sequence
                or type(response[1]) is not int or response[1] not in (0, 1)
                or not isinstance(response[2], dict)):
            raise TransportError('SSH 巡检响应格式无效')
        return response[1], response[2]

    async def close(self):
        if self.idle is not None:
            self.idle.cancel()
            self.idle = None
        self.process = self.stdout = None
        await self.resources.aclose()

    async def retire(self):
        async with self.sample_lock:
            await self.close()


def valid_ssh_destination(value):
    if not isinstance(value, str) or len(value) > 128:
        return False
    if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}',value):
        return True
    if ':' in value and '%' not in value:
        try:
            IPv6Address(value)
            return True
        except ValueError:
            pass
    return False


def ssh_command(alias, argv, *, connect_timeout=DEFAULT_SSH_CONNECT_TIMEOUT):
    if not valid_ssh_destination(alias):
        raise TransportError('SSH 别名格式无效')
    prefix = ['ssh','-T','-oBatchMode=yes','-oStrictHostKeyChecking=yes','-oPasswordAuthentication=no',
              '-oKbdInteractiveAuthentication=no','-oForwardAgent=no','-oClearAllForwardings=yes',
              f'-oConnectTimeout={connect_timeout}']
    return prefix + [alias,shlex.join(argv)]
