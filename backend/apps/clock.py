"""One source of time. Instants are stored in UTC, calendar days are Tashkent days."""

from calendar import monthrange
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("Asia/Tashkent")
DAY = timedelta(days=1)


def _system_time() -> datetime:
    """Tests and the demo data replace this function to travel in time."""
    return datetime.now(timezone.utc)


def now() -> datetime:
    return _system_time()


def today() -> date:
    return local_date(now())


def local_date(moment: datetime) -> date:
    return moment.astimezone(TIMEZONE).date()


def local_time(moment: datetime) -> time:
    return moment.astimezone(TIMEZONE).time()


def at(day: date, clock_time: time = time.min) -> datetime:
    """The instant at which this wall-clock time happens in Tashkent."""
    return datetime.combine(day, clock_time, tzinfo=TIMEZONE)


def month_of(day: date) -> date:
    return day.replace(day=1)


def months_later(day: date, months: int) -> date:
    """The same day of another month, or its last day if that one is shorter."""
    years, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    last = monthrange(years, month + 1)[1]
    return date(years, month + 1, min(day.day, last))


def next_month(month: date) -> date:
    return (month.replace(day=28) + timedelta(days=4)).replace(day=1)
