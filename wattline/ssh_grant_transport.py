"""Pinned, isolated OpenSSH client for the restricted grant protocol."""
import json
import os
from pathlib import Path
import re
import stat
from tempfile import TemporaryDirectory

from .managed_ssh import pinned_options
from .transport import PUBLICKEY_AUTH, TransportError, command, isolated_env

REMOTE_COMMAND = 'wattline-key-grant-v1'
BEFORE_AUTH = re.compile(
    rb'(?m)^(?:Host key verification failed\.|[A-Za-z0-9_.:@-]+: Permission denied \(publickey\)\.'
    rb'|ssh: connect to host [^\r\n]+ port [0-9]+: (?:Connection refused|Connection timed out|No route to host)'
    rb'|ssh: Could not resolve hostname [^\r\n]+)$'
)


def known_hosts_line(target):
    host = target['host']
    field = host if target['port'] == 22 else f"[{host}]:{target['port']}"
    return f"{field} {target['host_key']}"


def connection_info(source, target):
    import hashlib
    alias = 'wattline-' + hashlib.sha256(source.encode()).hexdigest()[:12]
    host, port, user = (target[k] for k in ('host','port','account'))
    return {'command':f'ssh -p {port} -o StrictHostKeyChecking=yes {user}@{host}',
            'config':f'Host {alias}\n  HostName {host}\n  User {user}\n  Port {port}\n  StrictHostKeyChecking yes',
            'alias':alias,'known_hosts':known_hosts_line(target),'host_fingerprint':target['host_fp']}


def copy_identity(path, managed, output):
    if path is None or path.resolve().is_relative_to(managed.directory.resolve()):
        raise OSError('missing dedicated provisioning identity')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_uid != os.geteuid() or info.st_nlink != 1):
            raise OSError('unsafe provisioning identity')
        raw = stream.read(65537)
        if not raw or len(raw)>65536:
            raise OSError('invalid provisioning identity')
        with os.fdopen(os.open(output, os.O_WRONLY|os.O_EXCL|os.O_CREAT, 0o600), 'wb') as copied:
            copied.write(raw)


async def grant_ssh(monitor, target, *, key=None, marker=None, fingerprint=None):
    payload = {'op':'grant','key':key,'marker':marker} if key is not None else {'op':'inspect','fingerprint':fingerprint}
    with TemporaryDirectory(prefix='wattline-grant-') as path:
        private, known, diagnostics = (Path(path)/name for name in ('identity','known_hosts','diagnostics'))
        try:
            copy_identity(monitor.config.ssh_grants_identity_file, monitor.managed_ssh, private)
            known.write_text(known_hosts_line(target)+'\n', encoding='ascii')
        except (OSError, RuntimeError):
            return {'state':'failed'}
        kind = target['host_key'].split()[0]
        algorithms = 'rsa-sha2-512,rsa-sha2-256' if kind == 'ssh-rsa' else kind
        options = pinned_options(known, algorithms) + [
            'BatchMode=yes','PreferredAuthentications=publickey','PasswordAuthentication=no',
            'KbdInteractiveAuthentication=no','NumberOfPasswordPrompts=0','ConnectTimeout=5',
            'RequestTTY=no','ProxyCommand=none','ProxyJump=none','LogLevel=VERBOSE',
        ]
        argv = ['ssh','-F','/dev/null','-T','-E',str(diagnostics),'-p',str(target['port']),'-i',str(private)]
        for option in options:
            argv.extend(('-o',option))
        argv.extend(('-l',target['account'],'--',target['host'],REMOTE_COMMAND))
        try:
            code, stdout, _ = await command(argv,json.dumps(payload).encode()+b'\n',
                                           timeout=15,limit=8192,env=isolated_env())
        except FileNotFoundError:
            return {'state':'failed'}
        except (TimeoutError, TransportError, OSError):
            return {'state':'possible'}
        if code == 0:
            try:
                result = json.loads(stdout)
                states = ('written','external','failed','possible') if key is not None else ('observed',)
                if (isinstance(result,dict) and set(result) <= {'state','platform','external'}
                        and result.get('state') in states and all(
                            type(result.get(field,False)) is bool for field in ('platform','external'))
                        and (result['state'] != 'observed' or {'platform','external'} <= result.keys())
                        and (result['state'] != 'written' or result.get('platform') is True)
                        and (result['state'] != 'external' or (result.get('external') is True
                                                               and result.get('platform') is False))):
                    return result
            except (UnicodeError, ValueError, TypeError):
                pass
        if code == 255:
            try:
                with diagnostics.open('rb') as stream:
                    stderr = b'\n'.join(stream.read(131072).splitlines())
                if not PUBLICKEY_AUTH.search(stderr) and BEFORE_AUTH.search(stderr):
                    return {'state':'failed'}
            except OSError:
                pass
        return {'state':'possible'}
