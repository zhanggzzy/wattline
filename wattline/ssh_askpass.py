"""OpenSSH askpass entry point. Only the private socket carries the password."""
import os
import socket
import sys


# OpenSSH readpass.c uses a 1024-byte buffer including the terminator.
ASKPASS_MAX_BYTES = 1023


def main():
    path = os.environ.get('WATTLINE_ASKPASS_SOCKET')
    if not path or os.environ.get('SSH_ASKPASS_PROMPT') in ('confirm', 'none'):
        return 1
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(2)
            client.connect(path)
            password = client.recv(ASKPASS_MAX_BYTES + 1)
            if not password:
                return 1
            # Read to EOF rather than assuming that one recv received the whole password.
            while part := client.recv(ASKPASS_MAX_BYTES + 1):
                password += part
                if len(password) > ASKPASS_MAX_BYTES:
                    return 1
            if len(password) > ASKPASS_MAX_BYTES:
                return 1
        sys.stdout.buffer.write(password + b'\n')
        return 0
    except OSError:
        return 1
