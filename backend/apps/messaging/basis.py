"""What every search for news has in common: when to speak, and how to say it once."""

import uuid
from collections.abc import Iterable
from datetime import datetime, time, timedelta
from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.centre.models import Centre
from apps.lessons.models import Lesson
from apps.messaging.models import MessageRule
from apps.messaging.templates import DEFAULTS, render, say_day
from apps.types import MessageKind

# Time to correct a mistake before others hear about it.
GRACE = timedelta(minutes=10)
MORNING, EVENING = time(8), time(21)  # nobody is disturbed outside of these hours
IN_TIME = timedelta(hours=2)  # the first lesson of tomorrow cannot wait until then
REMIND_AT = time(10)
REMIND_DAYS = timedelta(days=3)  # if the job did not run on the day itself
REPORT_AT = time(20, 30)  # most lessons are over, and it is not night yet
REPORT_WITHIN = timedelta(hours=1)
A_DAY = timedelta(days=1)
NEWS = timedelta(hours=1)  # so long it is worth saying that a child has come
UNREAD = timedelta(minutes=1)  # whoever has the chat open reads it by themselves
FORGOTTEN = timedelta(minutes=30)  # after a lesson there is time to mark it
FORGOTTEN_WITHIN = timedelta(hours=18)  # the last lessons are asked for in the morning


class Basis:
    """New messages of one centre. The session is bound to it."""

    _rules: dict[MessageKind, MessageRule]

    def __init__(self, session: AsyncSession, centre: Centre):
        self.session = session
        self.now = clock.now()
        self.today = clock.today()
        self.centre = ", ".join(filter(None, (centre.name, centre.phone)))
        self._rows: dict[tuple[str, str], dict[str, Any]] = {}

    def _add(
        self,
        kind: MessageKind,
        key: str,
        phones: Iterable[str | None],
        values: dict[str, str],
        *,
        expires_at: datetime,
        **about: uuid.UUID | None,
    ) -> None:
        rule = self._rules[kind]
        if not rule.is_enabled:
            return
        text = render(
            rule.text or DEFAULTS[kind].text, {"centre": self.centre, **values}
        )
        for phone in filter(None, phones):
            # Brothers in one group have one mother: she hears it once.
            self._rows.setdefault(
                (key, phone),
                {
                    "centre_id": self.session.info["scope"].centre_id,
                    "kind": kind,
                    "key": key,
                    "phone_number": phone,
                    "text": text,
                    "send_after": self._polite(expires_at),
                    "expires_at": expires_at,
                    **about,
                },
            )

    def _polite(self, expires_at: datetime) -> datetime:
        """Now, or in the morning if that is still early enough."""
        clock_time = clock.local_time(self.now)
        day = self.today if clock_time < MORNING else self.today + clock.DAY
        morning = clock.at(day, MORNING)
        if MORNING <= clock_time < EVENING or morning > expires_at - IN_TIME:
            return self.now
        return morning


def when(lesson: Lesson) -> dict[str, str]:
    return {
        "day": say_day(clock.local_date(lesson.starts_at)),
        "time": f"{clock.local_time(lesson.starts_at):%H:%M}",
    }
