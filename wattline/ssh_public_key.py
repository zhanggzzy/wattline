"""Plain OpenSSH key material and SHA-256 fingerprints for person grants."""
import base64
import binascii
import re
import subprocess
import unicodedata

FINGERPRINT = re.compile(r'SHA256:[A-Za-z0-9+/]{43}')
KEY_TYPE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._+@-]*')
ENCODED = re.compile(r'[A-Za-z0-9+/]+={0,2}')
KEYGEN_OUTPUT = re.compile(
    rb'[0-9]+ (SHA256:[A-Za-z0-9+/]{43}) wattline \(([^()\r\n]+)\)'
)


class KeyParserUnavailable(OSError):
    """The installed OpenSSH parser could not run."""


def clean(value):
    return all(unicodedata.category(char)[0] != 'C' and char not in '\u2028\u2029' for char in value)


def public_material(kind, encoded, *, allow_certificate=False):
    if not KEY_TYPE.fullmatch(kind) or not ENCODED.fullmatch(encoded):
        raise ValueError('invalid_public_key')
    if not allow_certificate and '-cert-' in kind:
        raise ValueError('invalid_public_key')
    try:
        blob = base64.b64decode(encoded, validate=True)
    except binascii.Error:
        raise ValueError('invalid_public_key') from None
    tag = kind.encode('ascii')
    if (not blob.startswith(len(tag).to_bytes(4, 'big') + tag)
            or base64.b64encode(blob).decode('ascii') != encoded):
        raise ValueError('invalid_public_key')
    return f'{kind} {encoded}'


def openssh_fingerprints(keys, *, allow_certificate=False):
    if not keys:
        return []
    # Only normalized algorithm/blob pairs reach OpenSSH. Supply a known comment
    # to keep output unambiguous across versions and never pass user comments.
    try:
        result = subprocess.run(
            ['/usr/bin/ssh-keygen', '-l', '-E', 'sha256', '-f', '-'],
            input=''.join(f'{key} wattline\n' for key in keys).encode('ascii'),
            capture_output=True, timeout=2, env={'LC_ALL': 'C'},
        )
    except (OSError, subprocess.TimeoutExpired):
        raise KeyParserUnavailable('OpenSSH key parser unavailable') from None
    lines = result.stdout.splitlines()
    # ssh-keygen can silently skip invalid lines in a file containing valid ones.
    if result.returncode != 0 or len(lines) != len(keys):
        raise ValueError('invalid_public_key')
    fingerprints = []
    for line in lines:
        match = KEYGEN_OUTPUT.fullmatch(line)
        if not match or (not allow_certificate and match[2].endswith(b'-CERT')):
            raise ValueError('invalid_public_key')
        fingerprints.append(match[1].decode('ascii'))
    return fingerprints


def person_public_key(value):
    if not clean(value):
        raise ValueError('invalid_public_key')
    fields = re.fullmatch(r' *([^ ]+) +([^ ]+)(?: +.*)?', value)
    if not fields:
        raise ValueError('invalid_public_key')
    key = public_material(*fields.groups())
    return key, openssh_fingerprints([key])[0]
