"""Database sessions that keep every centre inside its own data.

After login a session is bound to one centre (`enter_centre`). From then on
PostgreSQL itself hides the rows of other centres (row level security), so a
forgotten filter cannot leak them. An unbound session sees everything: it is used
only for login, /admin and background jobs that go through all centres.
"""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import Select, event, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import Session
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.audit.recorder import record_changes
from apps.open.events import tell
from apps.settings import settings

# Created by the migration. It has no login and is subject to row level security.
CENTRE_ROLE = "tizm_centre"

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    hide_parameters=True,  # names and phone numbers do not belong in logs
)


@dataclass(frozen=True)
class Scope:
    """Who is working and in which centre. `membership_id` is empty for jobs."""

    centre_id: uuid.UUID
    membership_id: uuid.UUID | None = None
    roles: tuple[str, ...] = ()


class CentreSession(Session):
    pass


AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    sync_session_class=CentreSession,
    expire_on_commit=False,
)

# Both settings are local to the transaction, so a pooled connection is always clean.
_ENTER = text(
    "SELECT set_config('role', :role, true), set_config('app.centre_id', :centre, true)"
)


def _enter_parameters(scope: Scope) -> dict[str, str]:
    return {"role": CENTRE_ROLE, "centre": str(scope.centre_id)}


async def enter_centre(session: AsyncSession, scope: Scope) -> None:
    session.info["scope"] = scope
    if session.in_transaction():
        await session.execute(_ENTER, _enter_parameters(scope))


@event.listens_for(CentreSession, "after_begin")
def _enter_on_begin(session: Session, transaction: Any, connection: Any) -> None:
    scope = session.info.get("scope")
    if scope is not None:
        connection.execute(_ENTER, _enter_parameters(scope))


def hide_deleted(statement: Select) -> Select:
    """Leave out soft-deleted rows of the selected tables (not of joined ones)."""
    entities = {d["entity"] for d in statement.column_descriptions if d.get("entity")}
    for entity in entities:
        deleted_at = getattr(entity, "deleted_at", None)
        if deleted_at is not None:
            statement = statement.where(deleted_at.is_(None))
    return statement


@event.listens_for(CentreSession, "do_orm_execute")
def _hide_deleted_everywhere(state: Any) -> None:
    """`.execution_options(include_deleted=True)` is the only way to see them."""
    internal = state.is_column_load or state.is_relationship_load
    if (
        isinstance(state.statement, Select)
        and not internal
        and not state.execution_options.get("include_deleted")
    ):
        state.statement = hide_deleted(state.statement)


@event.listens_for(CentreSession, "before_flush")
def _before_flush(session: Session, context: Any, instances: Any) -> None:
    scope = session.info.get("scope")
    if scope is None:
        return
    for row in session.new:
        if getattr(row, "centre_id", scope) is None:
            row.centre_id = scope.centre_id
    record_changes(session)
    tell(session)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionLocal() as session:
        yield session


SessionDependency = Annotated[AsyncSession, Depends(get_session)]
