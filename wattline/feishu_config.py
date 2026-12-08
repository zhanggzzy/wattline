"""Private, opt-in channel configuration. Credentials live in separate files."""
from pathlib import Path
import os
import stat
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator


ResourceId = Annotated[str, Field(pattern=r'^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$')]
ChatId = Annotated[str, Field(pattern=r'^oc_[A-Za-z0-9]{1,80}$')]
PublicationLabel = Annotated[str, Field(min_length=1, max_length=36)]
Publication = Annotated[dict[ResourceId, PublicationLabel], Field(min_length=1, max_length=20)]


def validate_labels(publication):
    labels = list(publication.values())
    if (any(label.strip() != label or not all(c.isalnum() or c in ' _-' for c in label)
            for label in labels) or len(set(labels)) != len(labels)):
        raise ValueError('published labels must be unique simple display labels')
    return publication


class WebhookSettings(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, hide_input_in_errors=True)
    url_file: Path
    signing_secret_file: Path | None = None
    sustained_seconds: int = Field(default=60, ge=10, le=3600, strict=True)
    max_attempts: int = Field(default=4, ge=1, le=6, strict=True)
    published: Publication

    _check_labels = field_validator('published')(validate_labels)


class BotSettings(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, hide_input_in_errors=True)
    app_id: str = Field(pattern=r'^cli_[A-Za-z0-9]{1,80}$')
    app_secret_file: Path
    tenant_key: str = Field(pattern=r'^[A-Za-z0-9_-]{1,80}$')
    bot_open_id: str = Field(pattern=r'^ou_[A-Za-z0-9]{1,80}$')
    groups: dict[ChatId, Publication] = Field(min_length=1, max_length=32)

    @field_validator('groups')
    @classmethod
    def check_labels(cls, groups):
        for publication in groups.values():
            validate_labels(publication)
        return groups


class FeishuSettings(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, hide_input_in_errors=True)
    webhook: WebhookSettings | None = None
    bot: BotSettings | None = None

    def resolve(self, directory):
        webhook, bot = self.webhook, self.bot
        if webhook:
            webhook = webhook.model_copy(update={
                'url_file':directory/webhook.url_file,
                'signing_secret_file':directory/webhook.signing_secret_file if webhook.signing_secret_file else None,
            })
        if bot:
            bot = bot.model_copy(update={'app_secret_file':directory/bot.app_secret_file})
        return self.model_copy(update={'webhook':webhook, 'bot':bot})


def secret(path):
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), 'rb') as fd:
            info = os.fstat(fd.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
                    or info.st_uid not in (0, os.geteuid())):
                raise ValueError
            raw = fd.read(2049).rstrip(b'\r\n')
            if not 0 < len(raw) <= 2048 or any(c < 33 or c > 126 for c in raw):
                raise ValueError
            return raw.decode('ascii')
    except (ValueError, OSError):
        raise ValueError('Feishu requires a readable owner-only credential file') from None
