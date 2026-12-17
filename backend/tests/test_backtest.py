"""The list of those who may leave, checked against those who have left."""

import random
import uuid
from datetime import date, time, timedelta
from uuid import UUID

import pytest
from sqlmodel import select

from apps import clock
from apps.analytics.backtest import (
    SOON,
    STEP,
    Look,
    WholeCentre,
    check_looks,
    check_risks,
)
from apps.analytics.facts import Facts, read_facts
from apps.analytics.learning import NAMES, learn
from apps.analytics.models import RiskCheck
from apps.db.session import AsyncSessionLocal, Scope, enter_centre
from apps.enrollment.models import Enrollment
from apps.lessons.models import Lesson, LessonAttendance
from apps.types import EnrollmentStatus, LeftReason, RoleCode
from tests.conftest import TODAY
from tests.test_analytics import Analyst

DAY, HOUR = timedelta(days=1), timedelta(hours=1)
LAST_LOOK = TODAY - SOON - DAY


@pytest.fixture
async def office(ceo, own) -> Analyst:
    return Analyst(ceo, own)


# --- learning -------------------------------------------------------------


def crowd(number: int, seed: int, chance) -> tuple[list[Facts], list[bool]]:
    luck = random.Random(seed)
    people = [
        Facts(
            groups=luck.choice([1, 1, 2]),
            months=luck.uniform(0, 12),
            missed=luck.choice([0, 0, 0, 1, 2, 4]),
            share=luck.choice([None, 50, 75, 90, 100]),
        )
        for _ in range(number)
    ]
    return people, [luck.random() < chance(one) for one in people]


def test_it_finds_what_matters():
    def chance(one: Facts) -> float:
        return 0.5 if one.missed >= 4 else 0.3 if one.months < 2 else 0.03

    people, answers = crowd(3000, 1, chance)
    model = learn(people, answers)
    weights = dict(zip(NAMES, model.weights[1:], strict=True))
    assert weights["missed"] > 0.4 and weights["new"] > 0.4
    assert abs(weights["debt"]) < 0.01  # nobody had one: nothing follows
    # On average it expects as many to leave as have left.
    expected = sum(model.chance(one) for one in people)
    assert expected == pytest.approx(sum(answers), rel=0.02)
    assert model.chance(Facts(groups=1, months=9, share=95)) < 0.1
    assert model.chance(Facts(groups=1, months=9, share=95, missed=5)) > 0.3
    assert type(model)(**model.to_json()).chance(people[0]) == pytest.approx(
        model.chance(people[0]), abs=1e-4
    )


def test_everybody_stays():
    people, answers = crowd(200, 2, lambda one: 0)
    assert learn(people, answers).chance(people[0]) < 0.02


# --- the check ------------------------------------------------------------


def looks_of(chance, count=12, size=150) -> list[Look]:
    """Somebody who has left is not there the next time."""
    looks = []
    for number in range(count):
        people, answers = crowd(size, 100 + number, chance)
        known = {uuid.uuid4(): one for one in people}
        left = {key for key, gone in zip(known, answers, strict=True) if gone}
        looks.append(Look(LAST_LOOK - number * STEP, known, left))
    return looks


def test_the_rules_are_good_enough():
    """Who misses four lessons in a row leaves: the rules know that already."""
    looks = looks_of(lambda one: 0.7 if one.missed >= 4 else 0.01)
    check = check_looks(looks)
    assert check.last_day == LAST_LOOK
    assert check.first_day == check.last_day - 2 * STEP
    assert check.left == sum(len(look.left) for look in looks[:3])
    assert check.caught > check.left * 0.8
    assert check.caught_by_model is not None and check.model is None


def test_the_model_has_seen_more():
    """Here the new ones leave, and no rule speaks about them."""
    looks = looks_of(lambda one: 0.6 if one.months < 2 else 0.02)
    check = check_looks(looks)
    assert check.caught_by_model > check.caught * 1.5
    assert check.model is not None
    assert 0 < check.listed_from < check.high_from < 1


def test_too_little_to_say_anything():
    assert check_looks([]) is None
    assert check_looks(looks_of(lambda one: 0.001)) is None
    short = check_looks(looks_of(lambda one: 0.3, count=3))
    assert short is not None and short.caught_by_model is None


# --- the past as it was ---------------------------------------------------


async def facts_of(world, day: date | None = None) -> dict[UUID, Facts]:
    async with AsyncSessionLocal() as session:
        await enter_centre(session, Scope(UUID(world.centre_id)))
        return await read_facts(WholeCentre(session), day)


async def test_the_past_is_seen_as_it_was(office, own, travel):
    """What we said on that day and what we would say about that day are the same."""
    then = date(2026, 11, 20)
    travel(then)
    for day in (2, 4, 6, 9, 11):
        await office.teach([date(2026, 11, day)])
    await office.teach([date(2026, 11, 13), date(2026, 11, 16)], "absent")
    said = await facts_of(own)
    one = said[UUID(office.student)]
    assert (one.missed, one.share) == (2, 71)

    travel(TODAY)
    await office.pay(400_000)
    await office.teach([date(2026, 12, 14), date(2026, 12, 16)])
    async with AsyncSessionLocal() as session:
        await enter_centre(session, Scope(UUID(own.centre_id)))
        query = select(Enrollment).where(Enrollment.student_id == UUID(office.student))
        enrollment = (await session.exec(query)).one()
        enrollment.status, enrollment.left_on = EnrollmentStatus.LEFT, TODAY
        await session.commit()
    assert await facts_of(own) == {}
    assert await facts_of(own, then) == said


async def test_from_the_data_to_the_page(office, own, log_in):
    """Thirty students: ten of them stopped coming and left, one has lost the group."""
    group_id = UUID(own.ids["group_id"])
    looked = LAST_LOOK
    starts = [clock.at(looked - 2 * n * DAY, time(15)) for n in range(8)]
    lessons = [
        Lesson(group_id=group_id, starts_at=start, ends_at=start + HOUR, status="held")
        for start in starts
    ]
    await office.write(*lessons)
    people = []
    for number in range(30):
        goes = number < 11
        left = looked + timedelta(days=10 + number) if goes else None
        people.append(await office.stay(date(2026, 6, 1), left))
    async with AsyncSessionLocal() as session:
        await enter_centre(session, Scope(UUID(own.centre_id)))
        query = select(Enrollment).where(Enrollment.student_id.in_(people))
        for enrollment in (await session.exec(query)).all():
            number = people.index(enrollment.student_id)
            if number == 10:
                enrollment.left_reason = LeftReason.GROUP_CLOSED
            for place, lesson in enumerate(lessons):
                # The newest lessons come first.
                came = not (number < 11 or number == 29) or place >= 4
                session.add(
                    LessonAttendance(
                        lesson_id=lesson.id,
                        student_id=enrollment.student_id,
                        enrollment_id=enrollment.id,
                        status="present" if came else "absent",
                    )
                )
        await session.commit()
        await check_risks(session, UUID(own.centre_id))
        await check_risks(session, UUID(own.centre_id))  # every week anew
        check = (await session.exec(select(RiskCheck))).one()
    assert (check.left, check.listed, check.caught) == (10, 11, 10)

    shown = (await office.look("risks"))["check"]
    assert shown == {
        "first_day": str(looked),
        "last_day": str(looked),
        "left": 10,
        "listed": 11,
        "caught": 10,
    }
    teacher = await log_in(own, RoleCode.TEACHER)
    assert (await teacher.get("/analytics/risks")).json()["check"] is None


async def test_the_order_of_the_model(office, own, log_in):
    """It finds somebody no rule speaks about, and keeps quiet before a teacher."""
    people, answers = crowd(800, 7, lambda one: 0.6 if one.months < 2 else 0.02)
    model = learn(people, answers)
    new = await office.stay(TODAY)
    old = await office.stay(date(2026, 1, 5))
    look = dict(first_day=TODAY, last_day=TODAY, left=20, listed=30, caught=5)
    await office.write(
        RiskCheck(
            **look,
            caught_by_model=12,
            model=model.to_json(),
            listed_from=0.3,
            high_from=0.999,
        )
    )
    rows = (await office.look("risks"))["students"]
    assert [row["student"]["id"] for row in rows] == [str(new)]
    assert 30 <= rows[0]["chance"] and not rows[0]["is_high"]
    assert rows[0]["reasons"] == [] and str(old) not in str(rows)
    teacher = await log_in(own, RoleCode.TEACHER)
    assert (await teacher.get("/analytics/risks")).json()["students"] == []
