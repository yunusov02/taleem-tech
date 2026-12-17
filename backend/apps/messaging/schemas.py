import uuid
from datetime import datetime

from pydantic import Field, field_validator, model_validator

from apps.messaging.webpush import check_keys, is_push_service
from apps.schemas import Input, Output, Reference
from apps.types import MessageChannel, MessageKind, MessageStatus


class MessageRead(Output):
    id: uuid.UUID
    kind: MessageKind
    status: MessageStatus
    channel: MessageChannel | None  # empty until it is sent
    phone_number: str
    text: str
    error: str | None
    created_at: datetime
    send_after: datetime
    sent_at: datetime | None
    student: Reference | None
    lead_id: uuid.UUID | None


class RuleInput(Input):
    kind: MessageKind
    is_enabled: bool
    use_sms: bool
    text: str | None = Field(default=None, max_length=1000)  # null: the usual text


class RulesInput(Input):
    """Kinds that are left out stay as they are."""

    rules: list[RuleInput] = Field(min_length=1, max_length=len(MessageKind))


class RuleRead(Output):
    kind: MessageKind
    is_enabled: bool
    use_sms: bool
    text: str | None
    default_text: str
    words: list[str]  # what may stand in braces


class RulesRead(Output):
    rules: list[RuleRead]
    # What the server is able to do, whatever the centre has chosen.
    telegram_bot: str | None  # its name, without @
    has_sms: bool


class PushKey(Output):
    key: str | None  # empty: this server sends no notifications


class PushAddress(Input):
    endpoint: str = Field(max_length=1000)

    @field_validator("endpoint")
    @classmethod
    def _known_service(cls, endpoint: str) -> str:
        if not is_push_service(endpoint):
            raise ValueError("Not an address of a push service")
        return endpoint


class PushDeviceInput(PushAddress):
    """What the browser gives for its notifications."""

    p256dh: str = Field(max_length=100)
    auth: str = Field(max_length=50)

    @model_validator(mode="after")
    def _keys_work(self):
        check_keys(self.p256dh, self.auth)
        return self
