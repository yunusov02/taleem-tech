"""Days without lessons. The month is then divided by fewer lessons."""

from datetime import date, timedelta

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.lessons.models import Holiday


def days_of(holiday: Holiday) -> list[date]:
    length = (holiday.ends_on - holiday.starts_on).days + 1
    return [holiday.starts_on + timedelta(days=n) for n in range(length)]


async def get_holidays(session: AsyncSession, first: date, last: date) -> set[date]:
    """Every free day between two days, both inclusive."""
    statement = select(Holiday).where(
        Holiday.starts_on <= last, Holiday.ends_on >= first
    )
    holidays = (await session.exec(statement)).all()
    return {day for h in holidays for day in days_of(h) if first <= day <= last}
