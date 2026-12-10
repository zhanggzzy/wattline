"""Linux forced command. Install and configure as root; execute as the target user."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import stat
import sys

from .ssh_grant_transport import REMOTE_COMMAND
from .ssh_public_key import FINGERPRINT, openssh_fingerprints, person_public_key, public_material

MAX_FILE = 1024 * 1024
MAX_LINE = 8192
NAME = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}')
MARKER = re.compile(r'wattline:[0-9a-f]{32}:[1-9][0-9]{0,18}:[1-9][0-9]{0,18}')
OPTION = re.compile(r'[a-zA-Z0-9-]+(?:="(?:[^"\\]|\\.)*")?')
FLAGS = frozenset('cert-authority restrict agent-forwarding no-agent-forwarding port-forwarding no-port-forwarding '
                  'pty no-pty user-rc no-user-rc x11-forwarding no-x11-forwarding no-touch-required verify-required'.split())
WITH_VALUE = frozenset('command environment expiry-time from permitlisten permitopen principals tunnel'.split())


def first_field(line):
    quoted, escaped = False, False
    for offset,char in enumerate(line):
        if escaped:
            escaped = False
        elif char == '\\' and quoted:
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif char in ' \t' and not quoted:
            return line[:offset],line[offset:].lstrip(' \t')
    if quoted:
        raise ValueError('unterminated options')
    return line,''


def check_options(block):
    i = 0
    while i<len(block):
        match = OPTION.match(block,i)
        if not match:
            raise ValueError('invalid options')
        name, delimiter, _ = match[0].partition('=')
        if name.lower() not in (WITH_VALUE if delimiter else FLAGS):
            raise ValueError('unsupported option')
        i = match.end()
        if i == len(block):
            return
        if block[i] != ',' or i+1 == len(block):
            raise ValueError('invalid option separator')
        i += 1
    raise ValueError('empty options')


def authorization_key(line):
    if len(line)>MAX_LINE or any(ord(ch)<32 and ch!='\t' for ch in line) or '\x7f' in line:
        raise ValueError('invalid authorization line')
    line = line.strip(' \t')
    if not line or line.startswith('#'):
        return None
    field, rest = first_field(line)
    try:
        return public_material(field, re.split(r'[ \t]+',rest,maxsplit=1)[0], allow_certificate=True)
    except ValueError:
        check_options(field)
        field, rest = first_field(rest)
    return public_material(field, re.split(r'[ \t]+',rest,maxsplit=1)[0], allow_certificate=True)


def parsed_fingerprints(raw):
    keys = [key for line in raw.decode('utf-8').split('\n') if (key := authorization_key(line))]
    return openssh_fingerprints(keys, allow_certificate=True)


def fingerprints(raw):
    return set(parsed_fingerprints(raw))


def platform_keys(raw):
    keys, markers = [], []
    for line in raw.decode('ascii').split('\n'):
        if not line or line.startswith('#'):
            continue
        key_type, encoded, marker = line.split(' ')
        if not MARKER.fullmatch(marker):
            raise ValueError('invalid platform authorization')
        keys.append(public_material(key_type, encoded))
        markers.append(marker)
    result = dict(zip(openssh_fingerprints(keys), markers, strict=True))
    if len(result) != len(keys):
        raise ValueError('duplicate platform authorization')
    return result


def safe_info(info, kind, owners, disallowed):
    if not kind(info.st_mode) or info.st_uid not in owners or info.st_mode & disallowed:
        raise OSError('unsafe path')


def read_file(name, directory, owners, *, required=False):
    try:
        fd = os.open(name,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW,dir_fd=directory)
    except FileNotFoundError:
        if required:
            raise
        return b''
    with os.fdopen(fd,'rb') as source:
        info = os.fstat(source.fileno())
        safe_info(info,stat.S_ISREG,owners,0o022)
        if info.st_nlink != 1 or info.st_size > MAX_FILE:
            raise OSError('unsafe authorization file')
        raw = source.read(MAX_FILE+1)
        if len(raw)>MAX_FILE:
            raise OSError('authorization file too large')
        return raw


@contextmanager
def account_lock(account, write):
    uid = os.geteuid()
    user = pwd.getpwuid(uid)
    if not uid or user.pw_name != account or not sys.platform.startswith('linux'):
        raise OSError('unexpected execution account')
    flags = os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    home = os.open(user.pw_dir,flags)
    try:
        safe_info(os.fstat(home),stat.S_ISDIR,{uid,0},0o022)
        directory = os.open('.ssh',flags,dir_fd=home)
        try:
            safe_info(os.fstat(directory),stat.S_ISDIR,{uid},0o077)
            # Lock the existing directory inode. Inspect does not create files.
            fcntl.flock(directory,(fcntl.LOCK_EX if write else fcntl.LOCK_SH)|fcntl.LOCK_NB)
            yield directory,uid
        finally:
            os.close(directory)
    finally:
        os.close(home)


def restricted_keys(path):
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts:
        raise OSError('restricted source must be absolute')
    flags = os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    parent = os.open('/',flags)
    try:
        for part in path.parts[1:-1]:
            next_parent = os.open(part, flags, dir_fd=parent)
            os.close(parent)
            parent = next_parent
            safe_info(os.fstat(parent),stat.S_ISDIR,{0},0o022)
        return read_file(path.name,parent,{0},required=True)
    finally:
        os.close(parent)


def protocol(args, payload, *, verify_endpoint=False):
    op = payload.get('op')
    if op == 'grant' and payload.keys() == {'op','key','marker'}:
        key, fp = person_public_key(payload['key'])
        marker = payload['marker']
        if key != payload['key'] or not MARKER.fullmatch(marker):
            raise ValueError('invalid grant')
    elif op == 'inspect' and payload.keys() == {'op','fingerprint'} and FINGERPRINT.fullmatch(payload['fingerprint']):
        fp = payload['fingerprint']
    else:
        raise ValueError('invalid operation')

    changed = False
    try:
        with account_lock(args.account, op=='grant') as (directory,uid):
            # Parse every source before deciding whether to write. Never modify an
            # existing manual entry, even if its options restrict the same key.
            original = read_file(args.platform,directory,{uid})
            restricted = parsed_fingerprints(restricted_keys(args.restricted))
            manual = set()
            for name in args.manual:
                manual |= fingerprints(read_file(name,directory,{uid,0}))
            platform = platform_keys(original)
            if verify_endpoint and (restricted != [fp] or fp in manual or fp in platform):
                return {'state':'failed'}
            outside = set(restricted) | manual
            if op == 'inspect':
                return {'state':'observed','platform':fp in platform,'external':fp in outside}
            if fp in platform:
                if platform[fp] != marker:
                    # An independently installed platform line must not be claimed
                    # as this attempt's write or broadened by appending a duplicate.
                    return {'state':'possible'}
                return {'state':'written','platform':True,'external':fp in outside}
            if fp in outside:
                return {'state':'external','platform':False,'external':True}
            body = original + (b'\n' if original and not original.endswith(b'\n') else b'') + f'{key} {marker}\n'.encode()
            if len(body)>MAX_FILE:
                raise ValueError('platform file is full')
            temp = '.wattline-' + secrets.token_hex(16)
            fd = os.open(temp,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600,dir_fd=directory)
            try:
                with os.fdopen(fd,'wb') as stream:
                    stream.write(body)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temp,args.platform,src_dir_fd=directory,dst_dir_fd=directory)
                changed = True
                os.fsync(directory)
            finally:
                if not changed:
                    os.unlink(temp,dir_fd=directory)
            if platform_keys(read_file(args.platform,directory,{uid},required=True)).get(fp) != marker:
                return {'state':'possible'}
            return {'state':'written','platform':True,'external':False}
    except (OSError, ValueError):
        return {'state':'possible' if changed else 'failed'}


def authorization_arguments(parser):
    parser.add_argument('--account',required=True)
    parser.add_argument('--platform',default='authorized_keys.wattline')
    parser.add_argument('--manual',action='append',required=True)
    parser.add_argument('--restricted',required=True)


def serve(args, *, inspect_only=False):
    names = [args.platform,*args.manual]
    if any(not NAME.fullmatch(name) for name in names) or len(names)!=len(set(names)):
        return 1
    try:
        raw = sys.stdin.buffer.read(8193)
        if len(raw)>8192:
            return 1
        payload = json.loads(raw)
        if inspect_only and payload.get('op') != 'inspect':
            return 1
        response = protocol(args,payload,verify_endpoint=inspect_only)
    except (TypeError, AttributeError, ValueError, OSError):
        response = {'state':'failed'}
    print(json.dumps(response,separators=(',',':')),flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser()
    authorization_arguments(parser)
    args = parser.parse_args()
    return serve(args) if os.environ.get('SSH_ORIGINAL_COMMAND') == REMOTE_COMMAND else 1


if __name__ == '__main__':
    sys.exit(main())
