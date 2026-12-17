import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, Index, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from apps.auth.models import Membership
from apps.db.basemodel import (
    TIMESTAMP,
    CentreOwned,
    Table,
    choice,
    reference,
    related,
)
from apps.types import CallDirection, CallState, PhoneService


class PhoneLine(Table, CentreOwned, table=True):
    """The centre's own contract with a telephone service. One for each centre."""

    __tablename__ = "phone_line"
    __table_args__ = (
        Index("uq_phone_line_centre", "centre_id", unique=True),
        Index("uq_phone_line_hook_key", "hook_key", unique=True),
    )

    service: PhoneService = Field(
        default=PhoneService.ONLINEPBX,
        sa_type=choice(PhoneService),
        nullable=False,
        sa_column_kwargs={"server_default": PhoneService.ONLINEPBX.value},
    )
    # pbx123.onpbx.ru, or the address of the operator: sip.operator.uz:5060
    domain: str = Field(max_length=100, nullable=False)
    # Only with our own exchange: how the operator knows the centre, and its number.
    login: str | None = Field(default=None, max_length=100)
    phone_number: str | None = Field(default=None, max_length=20)
    # Whoever has it can call at the expense of the centre: never shown.
    secret: str = Field(max_length=200, nullable=False)
    # A part of the address that the service calls: it proves itself in no other way.
    hook_key: str = Field(max_length=64, nullable=False)
    # A number that nobody knows becomes a lead.
    makes_leads: bool = Field(default=True, nullable=False)


class PhoneCall(Table, CentreOwned, table=True):
    """Who it was is not stored: the number is looked up when the call is shown."""

    __tablename__ = "phone_call"
    __table_args__ = (
        Index("uq_phone_call_external", "centre_id", "external_id", unique=True),
        Index("ix_phone_call_list", "centre_id", "started_at"),
        Index("ix_phone_call_number", "centre_id", "phone_number", "started_at"),
        Index(
            "ix_phone_call_to_call_back",
            "centre_id",
            postgresql_where=text("needs_call_back"),
        ),
        CheckConstraint("talk_seconds >= 0", name="talk_seconds"),
    )

    external_id: str = Field(max_length=64, nullable=False)
    direction: CallDirection = Field(sa_type=choice(CallDirection), nullable=False)
    state: CallState = Field(
        default=CallState.RINGING, sa_type=choice(CallState), nullable=False
    )
    # Of the other side. Empty: it is hidden.
    phone_number: str | None = Field(default=None, max_length=20)
    extensions: list[str] = Field(  # which of our telephones ring
        default_factory=list, sa_type=JSONB, nullable=False
    )
    # Empty: we do not know the person, so any branch may call back.
    branch_id: uuid.UUID | None = reference("branch.id", optional=True)
    membership_id: uuid.UUID | None = reference("membership.id", optional=True)

    started_at: datetime = Field(sa_type=TIMESTAMP, nullable=False)
    answered_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    ended_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    talk_seconds: int = Field(default=0, nullable=False)
    is_recorded: bool = Field(default=False, nullable=False)

    # Only the last missed call of a number. Any talk with it answers for it.
    needs_call_back: bool = Field(default=False, nullable=False)
    note: str | None = Field(default=None, max_length=1000)

    member: Membership | None = related()
