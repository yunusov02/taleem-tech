import uuid
from datetime import datetime

from pydantic import Field, field_validator

from apps.schemas import Input, Money, Output, Reference, partial
from apps.types import CallDirection, CallerKind, CallState, PhoneNumber


class LineInput(Input):
    """What stands in the cabinet of OnlinePBX."""

    domain: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]{2,99}$", max_length=100)
    # Not needed again to change the rest. It is never shown.
    secret: str | None = Field(default=None, min_length=4, max_length=200)
    makes_leads: bool = True

    @field_validator("domain", mode="before")
    @classmethod
    def without_address(cls, value: object) -> object:
        """People copy it from the address bar."""
        if not isinstance(value, str):
            return value
        return value.strip().lower().removeprefix("https://").rstrip("/")


class Extension(Input):
    membership_id: uuid.UUID
    extension: str = Field(pattern=r"^\d{2,5}$")


class ExtensionRead(Output):
    member: Reference
    extension: str


class LineRead(Output):
    domain: str
    makes_leads: bool
    hook_url: str  # has to be entered in the cabinet of the service
    last_call_at: datetime | None  # empty: nothing has come from there yet
    extensions: list[ExtensionRead]


class DialInput(Input):
    phone_number: PhoneNumber


class CallPerson(Output):
    kind: CallerKind
    name: str | None  # a lead may have none
    lead_id: uuid.UUID | None = None
    students: list[Reference] = []  # the student, or the children of this parent


class CallRead(Output):
    id: uuid.UUID
    direction: CallDirection
    state: CallState
    phone_number: str | None  # empty: it was hidden
    person: CallPerson | None  # empty: not known, or not for this reader
    member: Reference | None  # who has talked
    started_at: datetime
    talk_seconds: int
    is_recorded: bool
    needs_call_back: bool
    note: str | None


class LiveStudent(Reference):
    groups: list[str]
    balance: Money | None  # empty: not for this reader


class LiveLead(Output):
    id: uuid.UUID
    stage: str
    course: str | None
    notes: str | None


class LiveCall(CallRead):
    """What is worth knowing while the telephone rings."""

    answered_at: datetime | None
    students: list[LiveStudent] = []
    lead: LiveLead | None = None


class _Call(Input):
    note: str | None = Field(default=None, max_length=1000)
    needs_call_back: bool = False


CallUpdate = partial("CallUpdate", _Call)
