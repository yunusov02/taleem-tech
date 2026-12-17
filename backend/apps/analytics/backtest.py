"""Was the list right? The rules are asked about some months ago, when we know by now who
has left. The same past is what the model learns from.

A list that nobody has checked is an opinion. And a model is used only if it would have
found clearly more of those who left, with a list of the same length, in months that it
had not seen while it learnt.
"""

import uuid
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import delete, or_
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.analytics.facts import People, here_on, read_facts
from apps.analytics.learning import Model, learn
from apps.analytics.models import RiskCheck
from apps.analytics.risk import HIGH, MEDIUM, points_of
from apps.crud import save
from apps.enrollment.models import Enrollment
from apps.types import EnrollmentStatus, LeftReason

# "May leave" means: within a month. The signs are those of one month as well, so longer
# before that nothing can be seen yet.
SOON = timedelta(days=30)
STEP = SOON  # whoever has left is counted once
CHECKED = 3  # the last looks back are for the check, the ones before for learning
LOOKS = 24
FEWEST_STUDENTS = 20
FEWEST_LEFT = 10  # to say anything about the list
LEARNS_FROM = 40  # leavers
BETTER_BY = 1.15


@dataclass
class WholeCentre:
    """Nobody's eyes: work in the background."""

    session: AsyncSession

    def visible(self, model: Any) -> list:
        return []


@dataclass
class Look:
    """One day in the past: what was known then, and who has left since."""

    day: date
    people: People
    left: set[uuid.UUID]


async def look_back(viewer: WholeCentre) -> list[Look]:
    """The last one first."""
    looks = []
    last = clock.today() - SOON - clock.DAY
    for number in range(LOOKS):
        day = last - number * STEP
        people = await read_facts(viewer, day)
        # Before that attendance was not marked here: there is nothing to judge by.
        known = sum(one.share is not None for one in people.values())
        if known < FEWEST_STUDENTS or known * 2 < len(people):
            break
        gone, not_by_choice = await _gone(viewer.session, day, day + SOON)
        for student_id in not_by_choice:
            people.pop(student_id, None)
        looks.append(Look(day, people, gone & people.keys()))
    return looks


async def _gone(
    session: AsyncSession, day: date, later: date
) -> tuple[set[uuid.UUID], set[uuid.UUID]]:
    """Who is not here later, and who of them has finished or has lost the group."""
    stayed = select(Enrollment.student_id).where(here_on(later))
    by_choice = ~or_(
        Enrollment.status == EnrollmentStatus.COMPLETED,
        func.coalesce(Enrollment.left_reason == LeftReason.GROUP_CLOSED, False),
    )
    statement = (
        select(Enrollment.student_id, func.bool_or(by_choice))
        .where(here_on(day), Enrollment.student_id.not_in(stayed))
        .group_by(Enrollment.student_id)
    )
    gone, others = set(), set()
    for student_id, is_by_choice in await session.exec(statement):
        (gone if is_by_choice else others).add(student_id)
    return gone, others


Lister = Callable[[Look], Collection[uuid.UUID]]


def _by_rules(look: Look) -> list[uuid.UUID]:
    return [key for key, one in look.people.items() if points_of(one) >= MEDIUM]


def _count(looks: Sequence[Look], lister: Lister) -> tuple[int, int, int]:
    """Left, listed and both: every student once, however many looks have met them."""
    left, listed = set(), set()
    caught: set[uuid.UUID] = set()
    for look in looks:
        chosen = set(lister(look))
        left |= look.left
        listed |= chosen
        caught |= chosen & look.left
    return len(left), len(listed), len(caught)


def _teach(looks: Sequence[Look]) -> Model | None:
    if sum(len(look.left) for look in looks) < LEARNS_FROM:
        return None
    people, answers = [], []
    for look in looks:
        for student_id, one in look.people.items():
            people.append(one)
            answers.append(student_id in look.left)
    return learn(people, answers)


def _cut(chances: list[float], how_many: int) -> float:
    """From which chance on a list is so long."""
    if not how_many:
        return 1.0
    return sorted(chances, reverse=True)[how_many - 1]


def check_looks(looks: Sequence[Look]) -> RiskCheck | None:
    checked = looks[:CHECKED]
    if not checked:
        return None
    left, listed, caught = _count(checked, _by_rules)
    if left < FEWEST_LEFT:
        return None
    check = RiskCheck(
        first_day=checked[-1].day,
        last_day=checked[0].day,
        left=left,
        listed=listed,
        caught=caught,
    )

    # Whatever it learns from must have ended before the first day of the check.
    model = _teach([look for look in looks if look.day + SOON <= checked[-1].day])
    if model is None:
        return check

    def by_model(look: Look) -> list[uuid.UUID]:
        order = sorted(look.people, key=lambda key: -model.chance(look.people[key]))
        return order[: len(_by_rules(look))]

    check.caught_by_model = _count(checked, by_model)[2]
    if check.caught_by_model < caught * BETTER_BY:
        return check

    # It has passed. From now on it may learn from the last months as well.
    whole = _teach(looks)
    everybody = [one for look in checked for one in look.people.values()]
    chances = [whole.chance(one) for one in everybody]
    points = [points_of(one) for one in everybody]
    check.model = whole.to_json()
    check.listed_from = _cut(chances, sum(number >= MEDIUM for number in points))
    check.high_from = _cut(chances, sum(number >= HIGH for number in points))
    return check


async def check_risks(session: AsyncSession, centre_id: uuid.UUID) -> None:
    """Every week, for the centre that the session is bound to."""
    check = check_looks(await look_back(WholeCentre(session)))
    await session.exec(delete(RiskCheck).where(RiskCheck.centre_id == centre_id))
    await save(session, *([check] if check else []))
