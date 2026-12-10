"""Restricted Linux OpenSSH entry for the single Wattline platform key."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shlex
import sys

from . import host_probe, ssh_grant_helper
from .ssh_grant_transport import REMOTE_COMMAND, VERIFY_COMMAND


# Allows rolling forward the target first from AN-380. Only the exact known
# probe invocation is accepted, and only the installed probe is executed.
AN380_PROBE = 'aa582245704abed4594746548760c38c6c2fd679d58e536b081de46566cb8275'
SESSION = re.compile(r'-session ([0-9]{1,3}(?:\.[0-9]{1,16})?)')


def probe_request(original):
    if len(original) > 64 * 1024:
        return None
    prefix, separator, mode = original.rpartition(' --monitor')
    if not separator:
        return None
    script = Path(host_probe.__file__).read_text(encoding='utf-8')
    if (prefix != shlex.join(['python3', '-c', script])
            and hashlib.sha256(os.fsencode(prefix)).hexdigest() != AN380_PROBE):
        return None
    if mode == '':
        return 'sample', None
    if mode == '-identity':
        return 'identity', None
    session = SESSION.fullmatch(mode)
    if session and 1 <= (deadline := float(session[1])) <= 181:
        return 'session', deadline
    return None


def monitored_options(args, options):
    if not isinstance(options, dict) or options.get('mode') != 'ssh':
        raise ValueError('invalid monitoring request')
    for field, path in (('host_proc', args.host_proc), ('host_machine_id', args.host_machine_id)):
        if field in options and options[field] != str(path):
            raise ValueError('monitoring path does not match target configuration')
    # Do not forward arbitrary options, file names or process arguments to the
    # probe. Defaults, boot identity and enabled checks follow the collector.
    result = {field: options[field] for field in (
        'expected_host_id', 'expected_gpu_count', 'idle_memory_tolerance_mib',
        'monitor_container_resources', 'checks',
    ) if field in options}
    timeout = options.get('gpu_timeout', 6)
    if type(timeout) not in (int, float) or not 0 < timeout <= 60:
        raise ValueError('invalid GPU timeout')
    return dict(result, mode='ssh', host_proc=str(args.host_proc),
                host_machine_id=str(args.host_machine_id), gpu_timeout=timeout)


def main():
    parser = argparse.ArgumentParser()
    ssh_grant_helper.authorization_arguments(parser)
    parser.add_argument('--host-proc', type=Path, default=Path('/proc'))
    parser.add_argument('--host-machine-id', type=Path, default=Path('/etc/machine-id'))
    args = parser.parse_args()
    uid = os.geteuid()
    if (not sys.platform.startswith('linux') or not uid or pwd.getpwuid(uid).pw_name != args.account
            or any(not path.is_absolute() for path in (args.host_proc, args.host_machine_id))):
        return 1
    os.environ['PATH'] = '/usr/sbin:/usr/bin:/sbin:/bin'
    original = os.environ.get('SSH_ORIGINAL_COMMAND', '')
    if original in (REMOTE_COMMAND, VERIFY_COMMAND):
        return ssh_grant_helper.serve(args, inspect_only=original == VERIFY_COMMAND)
    requested = probe_request(original)
    if requested is None:
        return 1
    mode, deadline = requested

    def collect(options):
        probe = host_probe.monitor_identity if mode == 'identity' else host_probe.monitor
        return probe(monitored_options(args, options))

    if mode == 'session':
        return host_probe.monitor_session(deadline, collect)
    try:
        raw = sys.stdin.buffer.read(host_probe.POLL_REQUEST_LIMIT + 1)
        if len(raw) > host_probe.POLL_REQUEST_LIMIT:
            return 1
        options = json.loads(raw)
    except (OSError, ValueError, RecursionError):
        return 1
    code, response = host_probe.probe_response(lambda: collect(options))
    print(response, flush=True)
    return code


if __name__ == '__main__':
    sys.exit(main())
