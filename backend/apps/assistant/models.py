import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from apps import clock
from apps.auth.models import Membership
from apps.db.basemodel import (
    TIMESTAMP,
    CentreOwned,
    Table,
    choice,
    reference,
    related,
)
from apps.types import AssistantSource


class AssistantChat(Table, CentreOwned, table=True):
    """A conversation of one person. Nobody else sees it."""

    __tablename__ = "assistant_chat"
    __table_args__ = (Index("ix_assistant_chat_list", "membership_id", "asked_at"),)

    membership_id: uuid.UUID = reference("membership.id", index=False)
    title: str = Field(max_length=80, nullable=False)
    asked_at: datetime = Field(
        default_factory=clock.now, sa_type=TIMESTAMP, nullable=False
    )


class AssistantTurn(Table, CentreOwned, table=True):
    """A question with its answer.

    What the tools have returned is not kept: the next question reads it again, so an
    old balance cannot come back as a new one. A deleted chat leaves empty turns behind:
    the questions of a month are counted.
    """

    __tablename__ = "assistant_turn"
    __table_args__ = (Index("ix_assistant_turn_month", "centre_id", "created_at"),)

    chat_id: uuid.UUID | None = reference("assistant_chat.id", optional=True)
    question: str = Field(nullable=False)
    answer: str | None = Field(default=None)
    # Both are empty: the answer is being written.
    error: str | None = Field(default=None, max_length=50)
    tools: list[str] = Field(default_factory=list, sa_type=JSONB, nullable=False)
    input_tokens: int = Field(default=0, nullable=False)  # with the cached ones
    output_tokens: int = Field(default=0, nullable=False)


class AssistantConnection(Table, CentreOwned, table=True):
    """A program that somebody has let read Tizm in their name (OAuth)."""

    __tablename__ = "assistant_connection"

    membership_id: uuid.UUID = reference("membership.id")
    # Whoever has switched to one role connects with this role only.
    role_id: uuid.UUID | None = reference("role.id", optional=True)
    client_id: str = Field(nullable=False)
    name: str = Field(max_length=100, nullable=False)
    site: str = Field(max_length=255, nullable=False)  # whose program it is

    # Only hashes. The one before works for a minute: an answer may get lost.
    refresh_hash: str = Field(max_length=64, nullable=False)
    previous_hash: str | None = Field(default=None, max_length=64)
    refreshed_at: datetime = Field(
        default_factory=clock.now, sa_type=TIMESTAMP, nullable=False
    )
    ended_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)

    member: Membership = related()


class AssistantCall(Table, CentreOwned, table=True):
    """The journal: which tool was used, by whom and with what."""

    __tablename__ = "assistant_call"
    __table_args__ = (Index("ix_assistant_call_list", "centre_id", "created_at"),)

    membership_id: uuid.UUID = reference("membership.id")
    connection_id: uuid.UUID | None = reference(
        "assistant_connection.id", optional=True
    )
    source: AssistantSource = Field(sa_type=choice(AssistantSource), nullable=False)
    tool: str = Field(max_length=50, nullable=False)
    arguments: dict[str, Any] = Field(
        default_factory=dict, sa_type=JSONB, nullable=False
    )
    error: str | None = Field(default=None, max_length=200)
    milliseconds: int = Field(nullable=False)

    member: Membership = related()
    connection: AssistantConnection | None = related()
