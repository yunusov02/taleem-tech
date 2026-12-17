"""Centres next to each other: nobody's numbers, only what is usual."""

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy.exc import DBAPIError
from sqlmodel import select, text

from apps.analytics import compare
from apps.analytics.backtest import WholeCentre
from apps.analytics.compare import compare_centres, summarise
from apps.analytics.models import Benchmark
from apps.db.session import AsyncSessionLocal, Scope, enter_centre
from apps.types import ComparedBy, RoleCode
from tests.conftest import TODAY
from tests.factories import build_centre
from tests.test_money import Office

NOVEMBER = date(2026, 11, 1)


async def join(client, shares_figures=True) -> None:
    body = {"shares_figures": shares_figures}
    assert (await client.patch("/centre/settings", json=body)).status_code == 200


def test_never_fewer_than_five():
    some = [{ComparedBy.ATTENDANCE: Decimal(n)} for n in (60, 70, 80, 90)]
    assert summarise(some) == {}
    told = summarise([*some, {ComparedBy.ATTENDANCE: Decimal(100)}])
    assert told == {"attendance": {"low": 65, "middle": 80, "high": 95}}
    # One of them has nothing to say about leads: four is too few again.
    more = [{**one, ComparedBy.LEADS: Decimal(5)} for one in some]
    assert "leads" not in summarise([*more, {ComparedBy.ATTENDANCE: Decimal(100)}])


async def test_the_figures_of_a_centre(ceo, own, travel, monkeypatch):
    monkeypatch.setattr(compare, "ENOUGH", 1)
    office = Office(ceo, own)
    travel(date(2026, 11, 20))
    days = [date(2026, 11, day) for day in (2, 4, 6, 9)]
    await office.teach(days[:3])
    await office.teach(days[3:], "absent")
    await office.pay(50_000)
    travel(TODAY)
    await join(ceo)
    page = (await ceo.get("/analytics/comparison")).json()
    assert (page["first_month"], page["last_month"]) == ("2026-09-01", "2026-11-01")
    assert (page["takes_part"], page["centres"]) == (True, 0)
    own_figures = {row["name"]: Decimal(row["own"]) for row in page["rows"]}
    assert own_figures["attendance"] == 75
    earned = (await ceo.get("/analytics/students")).json()["value"]["per_month"]
    assert own_figures["per_student"] == round(Decimal(earned) / 1000) * 1000
    assert 0 < own_figures["collected"] < 100
    assert all(row["middle"] is None for row in page["rows"])


async def test_who_does_not_give_does_not_get(ceo, own, log_in, session):
    figures = {"attendance": {"low": 70, "middle": 80, "high": 90}}
    session.add(Benchmark(month=NOVEMBER, centres=7, figures=figures))
    await session.commit()
    page = (await ceo.get("/analytics/comparison")).json()
    assert (page["takes_part"], page["centres"], page["rows"]) == (False, 0, [])
    await join(ceo)
    page = (await ceo.get("/analytics/comparison")).json()
    assert page["centres"] == 7
    (row,) = [row for row in page["rows"] if row["name"] == "attendance"]
    assert (row["low"], row["middle"], row["high"]) == (70, 80, 90)
    teacher = await log_in(own, RoleCode.TEACHER)
    assert (await teacher.get("/analytics/comparison")).status_code == 403


async def test_only_those_who_agreed_are_counted(
    own, foreign, log_in, session, monkeypatch
):
    """Five agree, the sixth does not, the seventh has too few students."""
    monkeypatch.setattr(compare, "FEWEST_STUDENTS", 1)
    asked = []
    read = compare.read_figures

    async def look(viewer):
        asked.append(viewer.session.info.get("scope") or viewer)
        return {**await read(viewer), ComparedBy.ATTENDANCE: Decimal(len(asked) * 10)}

    monkeypatch.setattr(compare, "read_figures", look)
    worlds = [own, *[await build_centre(f"c{n}", n) for n in range(3, 7)]]
    for world in worlds:
        await join(await log_in(world))
    await compare_centres()
    await compare_centres()  # every week anew
    row = (await session.exec(select(Benchmark))).one()
    assert (row.month, row.centres) == (NOVEMBER, 5)
    assert len(asked) == 10
    assert row.figures["attendance"] == {"low": 65, "middle": 80, "high": 95}

    await join(await log_in(own), False)
    await compare_centres()
    await session.refresh(row)
    assert (row.centres, row.figures) == (4, {})

    monkeypatch.setattr(compare, "FEWEST_STUDENTS", 20)
    await compare_centres()
    await session.refresh(row)
    assert row.centres == 0


async def test_the_database_keeps_it_too(ceo, own, session):
    """Read by those who take part, written by none of them."""
    session.add(Benchmark(month=NOVEMBER, centres=7, figures={}))
    await session.commit()
    async with AsyncSessionLocal() as s:
        await enter_centre(s, Scope(UUID(own.centre_id)))
        assert (await s.exec(select(Benchmark.centres))).all() == []
    await join(ceo)
    async with AsyncSessionLocal() as s:
        await enter_centre(s, Scope(UUID(own.centre_id)))
        assert (await s.exec(select(Benchmark.centres))).one() == 7
        with pytest.raises(DBAPIError):
            await s.exec(text("UPDATE benchmark SET centres = 1"))


async def test_one_broken_centre_does_not_stop_the_rest(ceo, own, session, monkeypatch):
    async def broken(viewer, months):
        raise RuntimeError("no")

    await join(ceo)
    monkeypatch.setattr(compare, "count_students", broken)
    await compare_centres()
    assert (await session.exec(select(Benchmark.centres))).one() == 0


def test_whole_months_only(travel):
    travel(date(2026, 12, 31))
    assert compare.last_months()[-1] == NOVEMBER
    travel(date(2026, 12, 31) + timedelta(days=1))
    assert compare.last_months()[-1] == date(2026, 12, 1)
    assert WholeCentre(None).visible(Benchmark) == []
