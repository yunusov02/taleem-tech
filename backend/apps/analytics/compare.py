"""How a centre does next to the others.

A centre takes part only if it has said so, and only those who take part see the result.
What the others are told is one number in the middle and the range of the usual ones:
never of fewer than five centres, rounded, and without names. The numbers of a single
centre are not kept anywhere, so a mistake elsewhere cannot show them.
"""

import logging
from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from statistics import quantiles
from typing import Any

from sqlalchemy import Date, case, cast
from sqlmodel import func, select

from apps import clock
from apps.analytics.backtest import WholeCentre
from apps.analytics.facts import CAME, Viewer, here_on
from apps.analytics.models import Benchmark
from apps.analytics.students import count_students, earned_by_month, months_until
from apps.auth.tenancy import Tenant
from apps.centre.models import Centre, CentreSettings
from apps.centre.service import get_settings
from apps.crud import save
from apps.db.session import AsyncSessionLocal, Scope, enter_centre
from apps.enrollment.models import Enrollment
from apps.group.models import Group
from apps.lessons.models import Lesson, LessonAttendance
from apps.marketing.models import Lead
from apps.payments.billing import ZERO
from apps.payments.models import Payment
from apps.types import ComparedBy, GroupStatus, PaymentKind, PaymentStatus

logger = logging.getLogger(__name__)

FEWEST_CENTRES = 5
FEWEST_STUDENTS = 20  # a smaller one, or one that only tries Tizm, says little
ENOUGH = 20  # lessons marked, leads: from fewer no percentage
MONTHS = 3

UNKNOWN = {"low": None, "middle": None, "high": None}

Figures = dict[ComparedBy, Decimal]


def last_months() -> list[date]:
    this = clock.month_of(clock.today())
    return months_until(clock.month_of(this - clock.DAY), MONTHS)


def _percent(part: Any, whole: Any) -> Decimal | None:
    return Decimal(round(Decimal(part) * 100 / Decimal(whole))) if whole else None


async def read_figures(viewer: Viewer) -> Figures:
    """Of the last three whole months, so that one of them does not decide."""
    months = last_months()
    first, end = months[0], clock.next_month(months[-1])
    people = await count_students(viewer, months)
    earned = await earned_by_month(viewer, months)
    owed = sum((amount for amount, _ in earned.values()), ZERO)
    paying = sum(students for _, students in earned.values())
    were_here = sum(row["before"] + row["came"] for row in people)
    found = {
        ComparedBy.ATTENDANCE: await _attendance(viewer, first, end),
        ComparedBy.COLLECTED: _percent(
            min(await _received(viewer, first, end), owed), owed
        ),
        ComparedBy.LEFT: _percent(sum(row["left"] for row in people), were_here),
        ComparedBy.FILLED: await _filled(viewer),
        ComparedBy.LEADS: await _leads(viewer, first, end),
        ComparedBy.PER_STUDENT: (
            Decimal(round(owed / paying / 1000) * 1000) if paying else None
        ),
    }
    return {name: value for name, value in found.items() if value is not None}


async def _attendance(viewer: Viewer, first: date, end: date) -> Decimal | None:
    came = func.count().filter(LessonAttendance.status.in_(CAME))
    statement = (
        select(came, func.count())
        .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
        .where(
            Lesson.deleted_at.is_(None),
            Lesson.starts_at >= clock.at(first),
            Lesson.starts_at < clock.at(end),
            *viewer.visible(Lesson),
        )
    )
    here, marks = (await viewer.session.exec(statement)).one()
    return _percent(here, marks) if marks >= ENOUGH else None


async def _received(viewer: Viewer, first: date, end: date) -> Decimal:
    amount = case(
        (Payment.kind == PaymentKind.REFUND, -Payment.amount), else_=Payment.amount
    )
    statement = select(func.coalesce(func.sum(amount), 0)).where(
        Payment.status == PaymentStatus.APPROVED,
        Payment.paid_at >= clock.at(first),
        Payment.paid_at < clock.at(end),
        *viewer.visible(Payment),
    )
    return max((await viewer.session.exec(statement)).one(), ZERO)


async def _filled(viewer: Viewer) -> Decimal | None:
    """Places taken now, in the groups that have a limit."""
    taken = (
        select(func.count())
        .where(Enrollment.group_id == Group.id, here_on(cast(clock.today(), Date)))
        .correlate(Group)
        .scalar_subquery()
    )
    statement = select(
        func.sum(func.least(taken, Group.max_students)), func.sum(Group.max_students)
    ).where(
        Group.deleted_at.is_(None),
        Group.status == GroupStatus.ACTIVE,
        Group.max_students.is_not(None),
        *viewer.visible(Group),
    )
    students, places = (await viewer.session.exec(statement)).one()
    return _percent(students, places)


async def _leads(viewer: Viewer, first: date, end: date) -> Decimal | None:
    statement = select(func.count(Lead.student_id), func.count()).where(
        Lead.deleted_at.is_(None),
        Lead.created_at >= clock.at(first),
        Lead.created_at < clock.at(end),
        *viewer.visible(Lead),
    )
    students, leads = (await viewer.session.exec(statement)).one()
    return _percent(students, leads) if leads >= ENOUGH else None


# --- all of them ----------------------------------------------------------


def summarise(centres: Iterable[Figures]) -> dict[str, dict[str, int]]:
    """The usual range: half of the centres are in it."""
    values: dict[ComparedBy, list[Decimal]] = defaultdict(list)
    for figures in centres:
        for name, value in figures.items():
            values[name].append(value)
    told = {}
    for name, all_of_them in values.items():
        if len(all_of_them) < FEWEST_CENTRES:
            continue
        # "Inclusive" would be the number of one centre, if there are five of them.
        low, middle, high = quantiles(all_of_them, n=4, method="exclusive")
        step = 1000 if name is ComparedBy.PER_STUDENT else 1
        told[name.value] = {
            "low": round(low / step) * step,
            "middle": round(middle / step) * step,
            "high": round(high / step) * step,
        }
    return told


async def compare_centres() -> None:
    """Every week, about the last whole months."""
    async with AsyncSessionLocal() as session:
        statement = (
            select(Centre.id)
            .join(CentreSettings, CentreSettings.centre_id == Centre.id)
            .where(Centre.is_active, CentreSettings.shares_figures)
        )
        centres = (await session.exec(statement)).all()
    found = []
    for centre_id in centres:
        try:
            async with AsyncSessionLocal() as session:
                await enter_centre(session, Scope(centre_id))
                viewer = WholeCentre(session)
                (month,) = await count_students(viewer, last_months()[-1:])
                if month["studying"] >= FEWEST_STUDENTS:
                    found.append(await read_figures(viewer))
        except Exception:
            logger.exception("The centre %s is left out of the comparison", centre_id)
    async with AsyncSessionLocal() as session:
        month = last_months()[-1]
        statement = select(Benchmark).where(Benchmark.month == month)
        row = (await session.exec(statement)).first() or Benchmark(month=month)
        row.centres, row.figures = len(found), summarise(found)
        await save(session, row)


async def get_comparison(tenant: Tenant) -> dict[str, Any]:
    takes_part = (await get_settings(tenant.session)).shares_figures
    told: dict[str, Any] = {
        "takes_part": takes_part,
        "fewest": FEWEST_CENTRES,
        "centres": 0,
        "first_month": last_months()[0],
        "last_month": last_months()[-1],
        "rows": [],
    }
    if not takes_part:
        return told
    statement = select(Benchmark).order_by(Benchmark.month.desc()).limit(1)
    benchmark = (await tenant.session.exec(statement)).first()
    own = await read_figures(tenant)
    others = benchmark.figures if benchmark else {}
    told["centres"] = benchmark.centres if benchmark else 0
    told["rows"] = [
        {"name": name, "own": own.get(name), **UNKNOWN, **others.get(name.value, {})}
        for name in ComparedBy
        if name in own or name.value in others
    ]
    return told
