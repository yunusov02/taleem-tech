import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Index, text
from sqlmodel import Field

from apps.db.basemodel import (
    TIMESTAMP,
    CentreOwned,
    SoftDelete,
    Table,
    choice,
    reference,
    related,
)
from apps.student.models import Student
from apps.types import MessageChannel, MessageKind, MessageStatus


class Message(Table, CentreOwned, table=True):
    """What has been said to whom. Also the queue: the worker sends what is pending."""

    __table_args__ = (
        # The same thing is never said twice to the same person.
        Index("uq_message_key", "centre_id", "key", "phone_number", unique=True),
        Index(
            "ix_message_queue",
            "send_after",
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_message_list", "centre_id", "created_at"),
    )

    kind: MessageKind = Field(sa_type=choice(MessageKind), nullable=False)
    key: str = Field(max_length=120, nullable=False)
    phone_number: str = Field(max_length=20, nullable=False)
    text: str = Field(nullable=False)

    branch_id: uuid.UUID | None = reference("branch.id", optional=True)
    student_id: uuid.UUID | None = reference("student.id", optional=True)
    lead_id: uuid.UUID | None = reference("lead.id", optional=True)
    lesson_id: uuid.UUID | None = reference("lesson.id", optional=True)

    status: MessageStatus = Field(
        default=MessageStatus.PENDING, sa_type=choice(MessageStatus), nullable=False
    )
    send_after: datetime = Field(sa_type=TIMESTAMP, nullable=False)
    expires_at: datetime = Field(sa_type=TIMESTAMP, nullable=False)

    channel: MessageChannel | None = Field(default=None, sa_type=choice(MessageChannel))
    sent_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    attempts: int = Field(default=0, nullable=False)
    error: str | None = Field(default=None, max_length=300)

    student: Student | None = related()


class MessageRule(Table, CentreOwned, SoftDelete, table=True):
    """What a centre has changed. Without a row, templates.py decides."""

    __tablename__ = "message_rule"
    __table_args__ = (Index("uq_message_rule_kind", "centre_id", "kind", unique=True),)

    kind: MessageKind = Field(sa_type=choice(MessageKind), nullable=False)
    is_enabled: bool = Field(nullable=False)
    # SMS costs money: only for those who are not in Telegram, and only if allowed.
    use_sms: bool = Field(nullable=False)
    text: str | None = Field(default=None)  # empty: the usual text


class TelegramAccount(Table, table=True):
    """Who is behind a phone number in Telegram: they have shared it with our bot.

    Belongs to the person, not to a centre. Centres do not see this table.
    """

    __tablename__ = "telegram_account"

    telegram_id: int = Field(sa_type=BigInteger, nullable=False, unique=True)
    phone_number: str = Field(max_length=20, nullable=False, unique=True)
    name: str = Field(max_length=200, nullable=False)
    language: str = Field(max_length=2, nullable=False)  # uz, ru
    # The person has stopped the bot. Writing to it again opens it.
    blocked_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)


class PushDevice(Table, table=True):
    """A browser that shows notifications to whoever has logged in there.

    Belongs to the person, like `TelegramAccount`: centres do not see this table.
    """

    __tablename__ = "push_device"

    user_id: uuid.UUID = reference("users.id")
    endpoint: str = Field(max_length=1000, nullable=False, unique=True)
    p256dh: str = Field(max_length=100, nullable=False)
    auth: str = Field(max_length=50, nullable=False)
