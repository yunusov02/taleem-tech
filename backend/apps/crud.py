"""Small helpers shared by the services: paging, saving, partial updates."""

from typing import Annotated, Any

from fastapi import Depends, Query
from pydantic import BaseModel
from sqlalchemy import ColumnElement, Select, or_
from sqlalchemy.exc import IntegrityError
from sqlmodel import SQLModel, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.db.session import hide_deleted
from apps.errors import integrity_error


class _PageParameters:
    def __init__(
        self,
        q: str | None = Query(None, max_length=100, description="Search"),
        skip: int = Query(0, ge=0),
        limit: int = Query(20, ge=1, le=100),
    ):
        self.q = q.strip() if q else None
        self.skip = skip
        self.limit = limit


PageParameters = Annotated[_PageParameters, Depends()]


def matches(q: str | None, *columns: Any) -> list[ColumnElement[bool]]:
    """Search condition, or nothing. `%` and `_` in the query are plain characters."""
    if not q:
        return []
    return [or_(*(column.icontains(q, autoescape=True) for column in columns))]


async def paginate(
    session: AsyncSession, statement: Select, page: _PageParameters, *order_by: Any
) -> dict[str, Any]:
    """`{items, total}`. `total` counts all matching rows, not just this page."""
    statement = hide_deleted(statement)
    total = await session.scalar(
        select(func.count()).select_from(statement.options().subquery())
    )
    rows = await session.execute(
        statement.order_by(*order_by).offset(page.skip).limit(page.limit)
    )
    single = len(statement.column_descriptions) == 1
    # `unique`: a collection that is loaded in the same query repeats its parent.
    items = rows.scalars().unique().all() if single else rows.all()
    return {"items": items, "total": total}


async def save(session: AsyncSession, *rows: SQLModel, commit: bool = True) -> None:
    """Commit, turning a broken database rule into a readable 4xx answer.

    `commit=False` only sends the rows to the database, so that the rest of the same
    transaction can refer to them.
    """
    session.add_all(rows)
    try:
        await (session.commit() if commit else session.flush())
    except IntegrityError as error:
        # Inside a savepoint, whoever opened it goes back to it.
        if not session.in_nested_transaction():
            await session.rollback()
        raise integrity_error(error) from error


async def one_at_a_time(session: AsyncSession, what: str) -> None:
    """Others in this centre who want the same `what` wait until we have committed."""
    name = f"{session.info['scope'].centre_id}:{what}"
    await session.exec(
        select(func.pg_advisory_xact_lock(func.hashtextextended(name, 0)))
    )


def apply(row: SQLModel, data: BaseModel, *, exclude: set[str] | None = None) -> None:
    """Change only the fields that were sent."""
    for key, value in data.model_dump(exclude_unset=True, exclude=exclude).items():
        setattr(row, key, value)


async def soft_delete(session: AsyncSession, row: SQLModel) -> None:
    row.deleted_at = clock.now()
    await save(session, row)
