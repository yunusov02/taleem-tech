"""Notices what a centre's other programs want to know, by watching what is saved.

Nothing in the rest of the code has to remember it. The news is written in the same
transaction as the change: if the change is taken back, so is the news.
"""

import uuid
from typing import Any

from sqlalchemy import Text, Uuid, bindparam, inspect, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlmodel import Session

from apps import clock
from apps.types import LessonStatus, PaymentStatus, WebhookEvent

News = list[tuple[WebhookEvent, uuid.UUID]]

# Of these tables a new row is news.
CREATED = {
    "student": WebhookEvent.STUDENT_CREATED,
    "enrollment": WebhookEvent.ENROLLMENT_CREATED,
    "payment": WebhookEvent.PAYMENT_CREATED,
    "lead": WebhookEvent.LEAD_CREATED,
}
# And these fields, if they have changed.
WATCHED = {
    "student": {
        "first_name",
        "last_name",
        "phone_number",
        "birthday",
        "gender",
        "status",
        "branch_id",
        "custom_values",
    },
    "lead": {"name", "phone_number", "notes", "stage_id", "branch_id", "course_id"},
}
UPDATED = {
    "student": WebhookEvent.STUDENT_UPDATED,
    "lead": WebhookEvent.LEAD_UPDATED,
}

# One statement for everything that is saved at once: an Excel file brings hundreds. Who
# has not been told yet of a new student hears of the change together with the student.
# The lock: a message that is being written at this moment does not know of the change.
TELL = text(
    """
    WITH news AS (
        SELECT * FROM unnest(:events, :entities) AS each (event, entity_id)
    ), untold AS (
        SELECT webhook_id, entity_id, event FROM webhook_delivery
        WHERE entity_id = ANY(:entities) AND state = 'waiting' AND tries = 0
        FOR SHARE
    )
    INSERT INTO webhook_delivery
        (id, centre_id, created_at, webhook_id, event, entity_id, state, tries,
         next_try_at)
    SELECT gen_random_uuid(), webhook.centre_id, :now, webhook.id, news.event,
           news.entity_id, 'waiting', 0, :now
    FROM webhook
    JOIN news ON webhook.events ? news.event
    WHERE webhook.is_active AND webhook.deleted_at IS NULL
      AND NOT EXISTS (
        SELECT 1 FROM untold
        WHERE untold.webhook_id = webhook.id AND untold.entity_id = news.entity_id
          AND (untold.event = news.event
               OR (news.event LIKE '%.updated' AND untold.event LIKE '%.created'))
      )
    """
).bindparams(
    bindparam("events", type_=ARRAY(Text)), bindparam("entities", type_=ARRAY(Uuid))
)


def _has_become(row: Any, key: str, value: Any) -> bool:
    history = inspect(row).attrs[key].history
    return history.has_changes() and getattr(row, key) == value


def _change(row: Any) -> WebhookEvent | None:
    table = row.__tablename__
    if table in WATCHED:
        if getattr(row, "deleted_at", None) is not None:
            return None  # it is gone: there is nothing to show
        state = inspect(row)
        is_news = any(state.attrs[key].history.has_changes() for key in WATCHED[table])
        return UPDATED[table] if is_news else None
    if table == "payment" and _has_become(row, "status", PaymentStatus.CANCELLED):
        return WebhookEvent.PAYMENT_CANCELLED
    if table == "lesson" and _has_become(row, "status", LessonStatus.HELD):
        return WebhookEvent.LESSON_HELD
    if table == "enrollment" and row.left_on is not None:
        if inspect(row).attrs["left_on"].history.has_changes():
            return WebhookEvent.ENROLLMENT_ENDED
    return None


def find_news(session: Session) -> News:
    news = [
        (CREATED[row.__tablename__], row.id)
        for row in session.new
        if getattr(row, "__tablename__", None) in CREATED
    ]
    for row in session.dirty:
        event = _change(row)
        if event is not None:
            news.append((event, row.id))
    return news


# Most centres have no other programs: an Excel file must not be slower because of them.
LISTENS = text(
    "SELECT EXISTS (SELECT 1 FROM webhook"
    " WHERE centre_id = :centre_id AND is_active AND deleted_at IS NULL)"
)


def _is_heard(session: Session) -> bool:
    """Asked once for each request."""
    centre_id = session.info["scope"].centre_id
    known = session.info.setdefault("is_heard", {})
    if centre_id not in known:
        answer = session.connection().execute(LISTENS, {"centre_id": centre_id})
        known[centre_id] = answer.scalar()
    return known[centre_id]


def tell(session: Session) -> None:
    """Called before every flush of a session that belongs to a centre."""
    news = list(dict.fromkeys(find_news(session)))
    if news and _is_heard(session):
        session.connection().execute(
            TELL,
            {
                "now": clock.now(),
                "events": [event.value for event, _ in news],
                "entities": [entity_id for _, entity_id in news],
            },
        )
