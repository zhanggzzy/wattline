"""Dedicated instance credentials and short-lived host verification."""
import asyncio
import base64
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
from ipaddress import ip_address
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import sys
import tempfile
import time

from .transport import SSH_NO_MULTIPLEXING, TransportError, command, isolated_env

TOKEN_TTL = 300
TOKEN_LIMIT = 64
HOST_KEY_TYPES = ('ssh-ed25519', 'ecdsa-sha2-nistp256', 'ecdsa-sha2-nistp384',
                  'ecdsa-sha2-nistp521', 'ssh-rsa')


class EnrollmentError(Exception):
    def __init__(self, code, *, status=422, may_leave_key=False, local_trust_may_remain=False):
        super().__init__(code)
        self.code = code
        self.status = status
        self.may_leave_key = may_leave_key
        self.local_trust_may_remain = local_trust_may_remain


def canonical_host(host):
    try:
        return ip_address(host).compressed
    except ValueError:
        return host.lower()


@dataclass(frozen=True)
class HostKey:
    host: str
    kind: str
    encoded: str

    @classmethod
    def parse(cls, host, kind, encoded):
        if kind not in HOST_KEY_TYPES:
            raise ValueError('unsupported host key')
        key = base64.b64decode(encoded, validate=True)
        label = kind.encode()
        if not key.startswith(len(label).to_bytes(4, 'big') + label) or len(key) <= 4 + len(label):
            raise ValueError('invalid host key')
        return cls(host, kind, encoded)

    @property
    def line(self):
        return f'{self.host} {self.kind} {self.encoded}\n'

    @property
    def fingerprint(self):
        digest = hashlib.sha256(base64.b64decode(self.encoded)).digest()
        return 'SHA256:' + base64.b64encode(digest).decode().rstrip('=')

    @property
    def algorithms(self):
        return 'rsa-sha2-512,rsa-sha2-256' if self.kind == 'ssh-rsa' else self.kind


def file_stat(path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def owned_regular(path, disallowed):
    info = file_stat(path)
    return (info is not None and stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
            and not info.st_mode & disallowed)


def known_hosts_option(path):
    # This value is parsed by OpenSSH as a path list, with token expansion.
    path = str(path)
    if '${' in path or '\n' in path or '\r' in path:
        raise OSError('unsupported managed SSH path')
    path = path.replace('%', '%%').replace('\\', '\\\\').replace('"', '\\"')
    return f'UserKnownHostsFile="{path}"'


def pinned_options(path, algorithms=None):
    return ['StrictHostKeyChecking=yes', known_hosts_option(path), 'GlobalKnownHostsFile=/dev/null',
            'UpdateHostKeys=no', 'IdentitiesOnly=yes', 'IdentityAgent=none', 'ForwardAgent=no',
            'ClearAllForwardings=yes', 'PermitLocalCommand=no', 'VerifyHostKeyDNS=no',
            'CheckHostIP=no', 'CanonicalizeHostname=no', *[opt[2:] for opt in SSH_NO_MULTIPLEXING],
            *([f'HostKeyAlgorithms={algorithms}'] if algorithms else [])]


class ManagedSSH:
    def __init__(self, data_dir, *, run=command, clock=time.monotonic):
        self.directory = data_dir.absolute() / 'ssh'
        self.private = self.directory / 'id_ed25519'
        self.public = self.private.with_suffix('.pub')
        self.trust = self.directory / 'known_hosts'
        self.run = run
        self.clock = clock
        self.ready = False
        self.tokens = OrderedDict()

    async def initialize(self):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = self.directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise OSError('unsafe managed SSH directory')
        known_hosts_option(self.trust)
        if file_stat(self.private) is None and file_stat(self.public) is None:
            # Do not acquire a replacement identity if there is established managed trust.
            if self.read_trust():
                raise OSError('missing existing managed SSH identity')
            with tempfile.TemporaryDirectory(dir=self.directory) as tmp:
                staged = Path(tmp) / 'key'
                code, _, _ = await self.run(
                    ['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', 'wattline-managed', '-f', str(staged)],
                    env=isolated_env())
                if code:
                    raise OSError('managed SSH key generation failed')
                public = staged.with_suffix('.pub')
                staged.chmod(0o600)
                public.chmod(0o644)
                # Link rather than replace so neither existing name can be overwritten.
                os.link(staged, self.private)
                os.link(public, self.public)
        if not self.usable_key_files():
            raise OSError('missing or unsafe managed SSH key pair')
        code, derived, _ = await self.run(['ssh-keygen', '-y', '-P', '', '-f', str(self.private)],
                                          env=isolated_env(), limit=8192)
        actual = self.public.read_bytes().splitlines()
        if (code or len(actual) != 1 or not actual[0].startswith(b'ssh-ed25519 ')
                or derived.split()[:2] != actual[0].split()[:2]):
            raise OSError('invalid managed SSH key pair')
        self.read_trust()
        self.ready = True

    def usable_key_files(self):
        return owned_regular(self.private, 0o177) and owned_regular(self.public, 0o133)

    def require_ready(self):
        if not self.ready or not self.usable_key_files():
            raise EnrollmentError('managed_ssh_unavailable', status=503)

    def read_trust(self):
        if file_stat(self.trust) is None:
            return ''
        if not owned_regular(self.trust, 0o177):
            raise OSError('unsafe managed SSH host trust file')
        return self.trust.read_text(encoding='ascii')

    def trusted_key(self, host, content=None):
        content = self.read_trust() if content is None else content
        matches = set()
        for line in content.splitlines():
            fields = line.split()
            if fields and fields[0] == host:
                if len(fields) != 3:
                    raise ValueError('invalid managed SSH host trust entry')
                matches.add(HostKey.parse(*fields))
        if len(matches) > 1:
            raise EnrollmentError('managed_ssh_host_changed', status=409)
        return next(iter(matches), None)

    def check_trust(self, key, content=None):
        existing = self.trusted_key(key.host, content)
        if existing is not None and existing != key:
            raise EnrollmentError('managed_ssh_host_changed', status=409)
        return existing is not None

    def replace_trust(self, content):
        fd, temporary = tempfile.mkstemp(dir=self.directory)
        try:
            with os.fdopen(fd, 'w', encoding='ascii') as output:
                output.write(content)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, self.trust)
        finally:
            Path(temporary).unlink(missing_ok=True)

    def remember(self, key):
        previous = self.read_trust()
        if self.check_trust(key, previous):
            return None
        self.replace_trust(previous.rstrip('\n') + ('\n' if previous else '') + key.line)
        return previous

    def expire_tokens(self):
        now = self.clock()
        while self.tokens and next(iter(self.tokens.values()))[0] <= now:
            self.tokens.popitem(last=False)

    async def preflight(self, host, user, timeout):
        self.require_ready()
        address = canonical_host(host)
        try:
            previous = self.trusted_key(address)
            code, stdout, _ = await self.run(
                ['ssh-keyscan', '-T', str(timeout), '-t', 'ed25519,ecdsa,rsa', address],
                timeout=timeout + 2, limit=64 * 1024, env=isolated_env())
            observed = set()
            for line in stdout.decode('ascii').splitlines():
                fields = line.split()
                if len(fields) == 3 and not fields[0].startswith('#'):
                    try:
                        observed.add(HostKey.parse(address, *fields[1:]))
                    except ValueError:
                        continue
        except (OSError, ValueError, asyncio.TimeoutError, TransportError) as error:
            raise EnrollmentError('managed_ssh_host_unreachable', status=502) from error
        if code or not observed:
            raise EnrollmentError('managed_ssh_host_unreachable', status=502)
        # If already trusted, require the exact key and reject ambiguity within that algorithm.
        if previous:
            if {key for key in observed if key.kind == previous.kind} != {previous}:
                raise EnrollmentError('managed_ssh_host_changed', status=409)
            selected = previous
        else:
            kind = next(kind for kind in HOST_KEY_TYPES if any(key.kind == kind for key in observed))
            candidates = {key for key in observed if key.kind == kind}
            if len(candidates) != 1:
                raise EnrollmentError('managed_ssh_host_changed', status=409)
            selected = candidates.pop()
        self.expire_tokens()
        if len(self.tokens) == TOKEN_LIMIT:
            self.tokens.popitem(last=False)
        token = secrets.token_urlsafe(32)
        self.tokens[token] = self.clock() + TOKEN_TTL, host, user, selected
        return dict(host=host, kind=selected.kind, fingerprint=selected.fingerprint,
                    trusted=previous is not None, host_key_token=token)

    def consume(self, token, host, user, confirmed):
        self.require_ready()
        self.expire_tokens()
        binding = self.tokens.pop(token, None)
        if binding is None or binding[1:3] != (host, user):
            raise EnrollmentError('managed_ssh_confirmation_expired', status=409)
        key = binding[3]
        try:
            trusted = self.check_trust(key)
        except (OSError, ValueError) as error:
            raise EnrollmentError('managed_ssh_unavailable', status=503) from error
        if not trusted and not confirmed:
            raise EnrollmentError('managed_ssh_confirmation_required')
        return key

    @contextmanager
    def request_pin(self, key):
        with tempfile.TemporaryDirectory(prefix='wattline-ssh-', dir='/tmp') as home:
            root = Path(home)
            (root / '.ssh').mkdir(mode=0o700)
            with open(root / 'host-key', 'x', opener=_private_opener) as pin:
                pin.write(key.line)
            yield root

    async def install(self, home, key, user, password, timeout):
        helper = Path(sys.executable).with_name('wattline-ssh-askpass')
        if not helper.is_file() or not os.access(helper, os.X_OK):
            helper = shutil.which('wattline-ssh-askpass')
        if not shutil.which('ssh-copy-id') or not helper:
            raise EnrollmentError('managed_ssh_tools_unavailable', status=503)
        try:
            _, stdout, stderr = await self.run(['ssh', '-V'], timeout=3, limit=8192, env=isolated_env())
        except (OSError, asyncio.TimeoutError, TransportError) as error:
            raise EnrollmentError('managed_ssh_tools_unavailable', status=503) from error
        version = re.search(rb'OpenSSH_(\d+)\.(\d+)', stdout + stderr)
        if version is None or tuple(map(int, version.groups())) < (8, 4):
            raise EnrollmentError('managed_ssh_tools_unavailable', status=503)

        # Older ssh-copy-id constructs a shell command from its -i argument.
        # Give it a controlled temporary name, not an operator-configured path.
        identity = home / 'identity'
        identity.symlink_to(self.private)
        public = identity.with_suffix('.pub')
        public.symlink_to(self.public)
        socket_path = home / 'ask'
        secret = bytearray(password.get_secret_value(), 'utf-8')
        consumed = False

        async def serve(reader, writer):
            nonlocal consumed
            try:
                if not consumed:
                    consumed = True
                    server.close()
                    socket_path.unlink(missing_ok=True)
                    writer.write(secret)
                    secret[:] = bytes(len(secret))
                    await writer.drain()
            finally:
                writer.close()

        try:
            server = await asyncio.start_unix_server(serve, path=socket_path, start_serving=False)
            async with server:
                socket_path.chmod(0o600)
                await server.start_serving()
                env = dict(isolated_env(), HOME=str(home), SSH_ASKPASS=str(helper),
                           SSH_ASKPASS_REQUIRE='force', WATTLINE_ASKPASS_SOCKET=str(socket_path))
                # Keep ssh-copy-id's explicit -i precheck, but suppress OpenSSH's
                # implicit default IdentityFiles on the password-only connection.
                options = [*pinned_options(home / 'host-key', key.algorithms), 'IdentityFile=none',
                           'PreferredAuthentications=password,keyboard-interactive',
                           'NumberOfPasswordPrompts=1', f'ConnectTimeout={timeout}', 'LogLevel=DEBUG1']
                code, _, stderr = await self.run(
                    ['ssh-copy-id', '-i', str(public), '-F', '/dev/null',
                     *[item for opt in options for item in ('-o', opt)], f'{user}@{key.host}'],
                    timeout=3 * timeout + 5, limit=128 * 1024, env=env)
        except (OSError, asyncio.TimeoutError, TransportError) as error:
            # Once password was sent, timeout/disconnect cannot prove no remote write.
            raise EnrollmentError('managed_ssh_install' if consumed else 'managed_ssh_host_unreachable',
                                  status=502, may_leave_key=consumed) from error
        finally:
            secret[:] = bytes(len(secret))
            socket_path.unlink(missing_ok=True)
        if code:
            if re.search(rb'(?m)^Authenticated to [^\r\n]+using "(?:password|keyboard-interactive)"\.', stderr):
                raise EnrollmentError('managed_ssh_install', status=502, may_leave_key=True)
            if not consumed and (b'Host key verification failed' in stderr
                                 or b'REMOTE HOST IDENTIFICATION HAS CHANGED' in stderr):
                raise EnrollmentError('managed_ssh_host_changed', status=409)
            if b'Permission denied' in stderr or b'No more authentication methods' in stderr:
                stage = 'managed_ssh_login_rejected' if consumed else 'managed_ssh_login_unavailable'
                raise EnrollmentError(stage, status=502)
            raise EnrollmentError('managed_ssh_install' if consumed else 'managed_ssh_host_unreachable',
                                  status=502, may_leave_key=consumed)

    def probe_options(self, trust=None, algorithms=None):
        self.require_ready()
        trust = self.trust if trust is None else trust
        if not owned_regular(trust, 0o177):
            raise EnrollmentError('managed_ssh_unavailable', status=503)
        options = pinned_options(trust, algorithms) + ['FingerprintHash=sha256', 'LogLevel=DEBUG1',
            'PreferredAuthentications=publickey', 'BatchMode=yes', 'PasswordAuthentication=no',
            'KbdInteractiveAuthentication=no']
        return ['-F', '/dev/null', '-i', str(self.private), *['-o' + opt for opt in options]]


def _private_opener(path, flags):
    return os.open(path, flags, 0o600)
