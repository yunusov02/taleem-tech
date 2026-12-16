"""Base classes of every table.

Table names are singular. `users` and `groups` are the exceptions: their singular
forms are reserved words in PostgreSQL.
"""

import re
import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from sqlalchemy import DateTime, Numeric
from sqlalchemy import Enum as SAEnum
from sqlmodel import Field, Relationship, SQLModel

from apps import clock

# Stable constraint names, so that later migrations can refer to them.
SQLModel.metadata.naming_convention = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s",
    "pk": "pk_%(table_name)s",
}

TIMESTAMP = DateTime(timezone=True)
MONEY = Numeric(14, 2)


def choice(enum: type[Enum]) -> Any:
    """VARCHAR with a CHECK: adding a value later does not need ALTER TYPE."""
    return SAEnum(
        enum,
        name=re.sub(r"(?<!^)(?=[A-Z])", "_", enum.__name__).lower(),
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda members: [member.value for member in members],
    )


def reference(target: str, *, optional: bool = False, **options: Any) -> Any:
    """A foreign key. Always indexed: PostgreSQL does not do it by itself."""
    options = {"index": True, "nullable": optional, "foreign_key": target, **options}
    return Field(default=None, **options) if optional else Field(**options)


def related(**options: Any) -> Any:
    """A relationship that must be loaded explicitly.

    An unplanned load raises an error instead of quietly running one more query.
    """
    return Relationship(sa_relationship_kwargs={"lazy": "raise", **options})


class Table(SQLModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime = Field(
        default_factory=clock.now, sa_type=TIMESTAMP, nullable=False
    )


class SoftDelete(SQLModel):
    """Deleted rows stay in the table and are hidden by apps/db/session.py."""

    updated_at: datetime | None = Field(
        default=None,
        sa_type=TIMESTAMP,
        nullable=True,
        sa_column_kwargs={"onupdate": clock.now},
    )
    deleted_at: datetime | None = Field(default=None, sa_type=TIMESTAMP, nullable=True)


class CentreOwned(SQLModel):
    """Protected by row level security. `centre_id` is filled in on save."""

    centre_id: uuid.UUID = reference("centre.id")
