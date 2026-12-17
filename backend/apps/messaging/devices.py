"""Browsers that show notifications. They belong to people, centres do not see them."""

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import select

from apps import clock
from apps.db.session import AsyncSessionLocal
from apps.errors import ApiError, ErrorCode
from apps.messaging.models import PushDevice
from apps.messaging.schemas import PushDeviceInput
from apps.messaging.webpush import has_push
from apps.users.models import User

MOST = 10  # of one person: a forgotten browser gives its place to a new one


async def allow(user: User, data: PushDeviceInput) -> None:
    """The browser may have shown the notifications of somebody else before."""
    if not has_push():
        raise ApiError(ErrorCode.PUSH_OFF)
    row = PushDevice(user_id=user.id, **data.model_dump())
    new = {"user_id": user.id, "created_at": clock.now(), **data.model_dump()}
    async with AsyncSessionLocal() as session:
        await session.exec(
            insert(PushDevice)
            .values(row.model_dump())
            .on_conflict_do_update(index_elements=["endpoint"], set_=new)
        )
        newest = (
            select(PushDevice.id)
            .where(PushDevice.user_id == user.id)
            .order_by(PushDevice.created_at.desc())
            .limit(MOST)
        )
        await session.exec(
            delete(PushDevice).where(
                PushDevice.user_id == user.id, PushDevice.id.not_in(newest)
            )
        )
        await session.commit()


async def forget(user: User, endpoint: str) -> None:
    async with AsyncSessionLocal() as session:
        await session.exec(
            delete(PushDevice).where(
                PushDevice.endpoint == endpoint, PushDevice.user_id == user.id
            )
        )
        await session.commit()
