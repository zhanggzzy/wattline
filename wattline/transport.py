"""Bounded subprocess and SSH transport for the monitoring probes."""
import asyncio
from contextlib import asynccontextmanager
from ipaddress import IPv6Address
import logging
import os
from pathlib import Path
import re
import shlex
import signal
from tempfile import TemporaryDirectory
import time


DEFAULT_SSH_CONNECT_TIMEOUT = 5
SSH_NO_MULTIPLEXING = ('-oControlMaster=no', '-oControlPath=none')
SSH_POLL_IDLE_SECONDS = 30
SSH_POLL_RENEW_SECONDS = 300

log = logging.getLogger(__name__)


class TransportError(Exception):
    pass


@asynccontextmanager
async def output_pipe():
    read_fd, write_fd = os.pipe()
    with os.fdopen(read_fd, 'rb', buffering=0) as source, os.fdopen(write_fd, 'wb', buffering=0) as sink:
        reader = asyncio.StreamReader()
        pipe, _ = await asyncio.get_running_loop().connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(reader), source)
        try:
            yield reader, sink
        finally:
            pipe.close()


async def command(argv, payload=b'', timeout=15, limit=1024*1024):
    async def read(stream):
        result = bytearray()
        while chunk := await stream.read(16384):
            result.extend(chunk)
            if len(result)>limit:
                raise TransportError('节点检查输出超过上限')
        return bytes(result)

    # Bound both output reads and the client wait. If an inherited writer
    # keeps a pipe open, the command times out and runs the cleanup below.
    env = {key:value for key,value in os.environ.items() if key in ('PATH','HOME','LANG','LC_ALL','SSH_AUTH_SOCK')}
    async with output_pipe() as (stdout, out), output_pipe() as (stderr, err):
        process = await asyncio.create_subprocess_exec(*argv, stdin=asyncio.subprocess.PIPE,
            stdout=out, stderr=err, start_new_session=True, env=env)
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
            if process.returncode is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if process.stdin.transport.get_write_buffer_size():
                process.stdin.transport.abort()
            else:
                process.stdin.close()
            await process.wait()


class PollingSSH:
    """Own OpenSSH control sockets for one scheduled sampler."""

    def __init__(self, run):
        self.run = run
        self.sample_lock = asyncio.Lock()
        self.directory = None
        self.renew_at = 0
        self.available = True

    async def options(self):
        if self.directory is not None and time.monotonic() >= self.renew_at:
            await self.close()
        if self.directory is None and self.available:
            try:
                # A short base also leaves room for OpenSSH's temporary socket suffix.
                self.directory = TemporaryDirectory(prefix='wl-ssh-', dir='/tmp')
            except OSError:
                self.available = False
                log.warning('Unable to create a private SSH control directory for a Wattline sampler')
            else:
                self.renew_at = time.monotonic() + SSH_POLL_RENEW_SECONDS
        if self.directory is None:
            return SSH_NO_MULTIPLEXING
        return ['-oControlMaster=auto', f'-oControlPersist={SSH_POLL_IDLE_SECONDS}',
                '-oForwardX11=no', '-oTunnel=no', '-S', f'{self.directory.name}/%C']

    async def stop(self, socket):
        # Control-only. Ignore SSH config, including any rules that could run external commands.
        try:
            await self.run(['ssh', '-F', '/dev/null', '-S', str(socket), '-O', 'exit', 'localhost'], b'', 1)
        except (OSError, TransportError, asyncio.TimeoutError):
            pass  # A remaining idle master still has a bounded ControlPersist.

    async def close(self):
        directory = self.directory
        if directory is None:
            return
        try:
            sockets = [entry for entry in Path(directory.name).iterdir() if entry.is_socket()]
            await asyncio.gather(*(self.stop(socket) for socket in sockets))
            directory.cleanup()
        except OSError:
            log.warning('Unable to clean up a private SSH control directory for a Wattline sampler')
        self.directory = None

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
