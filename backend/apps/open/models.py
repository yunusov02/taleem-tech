"""Other programs of a centre: its site, its bot, a bookkeeping program."""

import uuid
from datetime import datetime

from sqlalchemy import Index, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from apps import clock
from apps.auth.models import Membership
from apps.db.basemodel import (
    TIMESTAMP,
    CentreOwned,
    SoftDelete,
    Table,
    choice,
    reference,
    related,
)
from apps.types import DeliveryState, WebhookEvent


class ApiKey(Table, CentreOwned, table=True):
    """A key belongs to the centre: it goes on working when its author has left."""

    __tablename__ = "api_key"
    __table_args__ = (Index("uq_api_key_hash", "key_hash", unique=True),)

    name: str = Field(max_length=100, nullable=False)
    # The key itself is shown once. Its first letters tell one from another.
    starts_with: str = Field(max_length=16, nullable=False)
    key_hash: str = Field(max_length=64, nullable=False)
    permissions: list[str] = Field(sa_type=JSONB, nullable=False)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)
    used_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    ended_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)

    created_by: Membership | None = related()


class Webhook(Table, CentreOwned, SoftDelete, table=True):
    """Where to send the news of a centre."""

    url: str = Field(max_length=500, nullable=False)
    events: list[str] = Field(sa_type=JSONB, nullable=False)
    # Signs what we send. The other side has to know it, so it is not a hash.
    secret: str = Field(max_length=64, nullable=False)
    is_active: bool = Field(default=True, nullable=False)
    # Nothing has been accepted since then. Too long, and it is switched off.
    failing_since: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)


class WebhookDelivery(Table, CentreOwned, table=True):
    """One piece of news for one address. Written together with the change itself, so
    nothing gets lost and nothing is told that has not happened."""

    __tablename__ = "webhook_delivery"
    __table_args__ = (
        Index(
            "ix_webhook_delivery_waiting",
            "next_try_at",
            postgresql_where=text("state = 'waiting'"),
        ),
        Index("ix_webhook_delivery_list", "webhook_id", "created_at"),
        Index("ix_webhook_delivery_entity_id", "entity_id"),
    )

    webhook_id: uuid.UUID = reference("webhook.id", index=False)
    event: WebhookEvent = Field(sa_type=choice(WebhookEvent), nullable=False)
    entity_id: uuid.UUID | None = Field(default=None)
    # Written at the first try: every next one says the same.
    body: str | None = Field(default=None)
    state: DeliveryState = Field(
        default=DeliveryState.WAITING, sa_type=choice(DeliveryState), nullable=False
    )
    tries: int = Field(default=0, nullable=False)
    next_try_at: datetime = Field(
        default_factory=clock.now, sa_type=TIMESTAMP, nullable=False
    )
    tried_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    answer: str | None = Field(default=None, max_length=50)  # "200", "timeout"
