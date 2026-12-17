"""The month of a centre on two or three printed pages, for its director."""

import uuid
from datetime import date
from typing import Any

from sqlalchemy import case
from sqlmodel import func, select

from apps import clock
from apps.analytics.facts import CAME
from apps.analytics.marketing import count_sources
from apps.analytics.students import count_students, last_day
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.documents.paper import Paper, money
from apps.documents.words import Language, name_of, say_date, say_month
from apps.finance.report import get_groups, get_profit, in_branch
from apps.lessons.models import Lesson, LessonAttendance
from apps.types import CashCategory


async def _attendance(tenant: Tenant, months: list[date]) -> list[str]:
    came = case((LessonAttendance.status.in_(CAME), 1))
    shares = []
    for month in months:
        statement = (
            select(func.count(came), func.count())
            .select_from(LessonAttendance)
            .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
            .where(
                Lesson.deleted_at.is_(None),
                Lesson.starts_at >= clock.at(month),
                Lesson.starts_at < clock.at(clock.next_month(month)),
                *tenant.visible(Lesson),
            )
        )
        here, marked = (await tenant.session.execute(statement)).one()
        shares.append(f"{round(here * 100 / marked)}%" if marked else "–")
    return shares


def _heading(paper: Paper, word: str) -> None:
    if paper.y > paper.h - 60:
        paper.add_page()
    paper.ln(5)
    paper.line_of(paper.say(word), bold=True, size=12.5, height=8)
    paper.set_font("Noto", size=9.5)


def _table(
    paper: Paper, widths: tuple[int, ...], titles: list[str], rows: list[list[str]]
) -> Any:
    with paper.table(
        col_widths=widths,
        text_align=("LEFT", *["RIGHT"] * (len(widths) - 1)),
        line_height=6.5,
        padding=(0.5, 1.5),
        borders_layout="HORIZONTAL_LINES",
    ) as table:
        for row in (titles, *rows):
            table.row(row)


async def draw_month(
    tenant: Tenant, month: date, branch_id: uuid.UUID | None, language: Language
) -> Paper:
    profit = await get_profit(tenant, month, branch_id)
    groups = await get_groups(tenant, month, branch_id)
    tenant = await in_branch(tenant, branch_id)
    before = clock.month_of(month - clock.DAY)
    people = await count_students(tenant, [before, month])
    shares = await _attendance(tenant, [before, month])
    sources = await count_sources(tenant, month, last_day(month))

    paper = Paper(language)
    say = paper.say
    place = tenant.centre.name
    if branch_id is not None:
        branch = await tenant.get(Branch, branch_id)
        place = f"{place}, {branch.name}"
    paper.line_of(place, size=10)
    title = f"{say('month_report')}: {say_month(month, language)}"
    paper.line_of(title, bold=True, size=16, height=10)
    if last_day(month) == clock.today():
        today = say_date(clock.today(), language)
        paper.line_of(say("until_day", day=today), size=9.5)

    _heading(paper, "money")
    months = [say("this_month"), say("last_month")]

    def cell(amount: Any) -> str:
        return money(amount) if amount else "–"

    rows = []
    for is_income, word in ((True, "income"), (False, "expense")):
        lines = [row for row in profit["rows"] if row["is_income"] is is_income]
        total = [sum(row[key] for row in lines) for key in ("amount", "previous")]
        rows.append([say(word).upper(), *map(cell, total), ""])
        rows += [
            [
                (
                    say("lessons_money")
                    if row["category"] is CashCategory.STUDENT_PAYMENT
                    else name_of(row["category"], language)
                ),
                cell(row["amount"]),
                cell(row["previous"]),
                cell(row["plan"]),
            ]
            for row in lines
        ]
    older = profit["months"][-2]
    rows.append(
        [
            say("profit").upper(),
            money(profit["profit"]),
            money(older["income"] - older["expense"]),
            "",
        ]
    )
    rows.append([say("received"), money(profit["received"]), "", ""])
    _table(paper, (40, 22, 22, 22), [say("article"), *months, say("plan")], rows)

    _heading(paper, "people")
    last, now = people
    _table(
        paper,
        (40, 22, 22),
        ["", *months],
        [
            [say(key), str(now[key]), str(last[key])]
            for key in ("studying", "came", "left")
        ]
        + [[say("attendance"), shares[1], shares[0]]],
    )

    if sources:
        _heading(paper, "advertising")
        titles = ["source", "leads", "trials", "became", "paid"]
        _table(
            paper,
            (34, 16, 20, 24, 26),
            [say(word) for word in titles],
            [
                [
                    name_of(row["source"], language),
                    str(row["leads"]),
                    str(row["trials"]),
                    str(row["students"]),
                    cell(row["received"]),
                ]
                for row in sources
            ],
        )

    if groups["groups"]:
        _heading(paper, "group_profits")
        titles = ["groups", "people", "income", "teacher", "profit"]
        _table(
            paper,
            (36, 18, 24, 24, 24),
            [say(word) for word in titles],
            [
                [
                    row["name"],
                    str(row["students"]),
                    cell(row["income"]),
                    cell(row["teacher"]),
                    money(row["profit"]),
                ]
                for row in reversed(groups["groups"])
            ],
        )
    return paper
