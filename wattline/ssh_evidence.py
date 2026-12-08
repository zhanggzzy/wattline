"""Optional, display-only observations from a local normalized exporter."""
import os
import stat
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class SSHEvent(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    account: str = Field(pattern=r'^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$')
    kind: Literal['login', 'logout']
    at: int = Field(gt=0)


class SSHFeed(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    host_id: str = Field(pattern=r'^[a-f0-9]{32}$')
    boot_id: str = Field(pattern=r'^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$')
    at: int = Field(gt=0)
    events: list[SSHEvent] = Field(max_length=24)


def read_events(path, host, boot, now, window_ms):
    unavailable = {'state': 'unavailable'}
    try:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
                    or info.st_uid not in (os.geteuid(), 0)):
                return unavailable
            raw = stream.read(8193)
        if len(raw) > 8192:
            return unavailable
        feed = SSHFeed.model_validate_json(raw.decode('utf-8'))
    except (OSError, UnicodeError, ValidationError):
        return unavailable
    if (feed.host_id != host or feed.boot_id != boot or not 0 <= now - feed.at <= window_ms
            or any(event.at > feed.at for event in feed.events)):
        return unavailable
    events = sorted((event for event in feed.events if now - event.at <= window_ms),
                    key=lambda event: event.at, reverse=True)
    return {'state': 'observed' if events else 'empty',
            'events': [event.model_dump() for event in events]}
