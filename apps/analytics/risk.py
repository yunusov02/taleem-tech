"""Students who may leave soon, and why we think so.

Simple rules that a person can check, each with its points. If enough students have left
to learn from, and what was learnt finds more of them than the rules do (backtest.py),
the order comes from there; the reasons are told by the rules all the same.

The list is for those who call: what they have talked about is written down, and then
the student is left in peace for a while.
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import joinedload
from sqlmodel import select

from apps import clock
from apps.analytics.facts import Facts, read_facts
from apps.analytics.learning import Model
from apps.analytics.models import RiskCheck, StudentContact
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.crud import save
from apps.enrollment.models import Enrollment
from apps.finance.report import in_branch
from apps.group.models import Group
from apps.group.service import TAKES_PLACE
from apps.student.models import Student
from apps.types import RiskReason

HIGH, MEDIUM = 50, 25
ROWS = 200
QUARTER = timedelta(days=90)

POINTS = {
    RiskReason.MISSED_ROW: 40,  # three lessons in a row or more
    RiskReason.MISSED_TWO: 20,
    RiskReason.LOW_ATTENDANCE: 25,  # under 60% in a month
    RiskReason.ATTENDANCE_FELL: 15,  # by a quarter or more
    RiskReason.DEBT: 25,  # and has paid nothing for a month
    RiskReason.LOW_GRADES: 10,  # under 3 on average
    RiskReason.NO_HOMEWORK: 10,  # three or more not done in a month
    RiskReason.FROZEN_LONG: 25,  # for more than a month
}
LOW_ATTENDANCE, FELL_BY, LOW_GRADE, NOT_DONE, LONG_BREAK = 60, 25, 3, 3, 30


def find_reasons(one: Facts) -> dict[RiskReason, Decimal]:
    """The rules. The number is what the reason is about: lessons, percent, money."""
    found = {}
    if one.missed >= 3:
        found[RiskReason.MISSED_ROW] = Decimal(one.missed)
    elif one.missed == 2:
        found[RiskReason.MISSED_TWO] = Decimal(one.missed)
    if one.share is not None:
        fell = 0 if one.share_before is None else one.share_before - one.share
        if one.share < LOW_ATTENDANCE:
            found[RiskReason.LOW_ATTENDANCE] = Decimal(one.share)
        elif fell >= FELL_BY:
            found[RiskReason.ATTENDANCE_FELL] = Decimal(fell)
    if one.debt:
        found[RiskReason.DEBT] = one.debt
    if one.grade is not None and one.grade < LOW_GRADE:
        found[RiskReason.LOW_GRADES] = round(one.grade, 1)
    if one.homework_missed >= NOT_DONE:
        found[RiskReason.NO_HOMEWORK] = Decimal(one.homework_missed)
    if one.frozen_days > LONG_BREAK:
        found[RiskReason.FROZEN_LONG] = Decimal(one.frozen_days)
    return found


def points_of(one: Facts) -> int:
    return sum(POINTS[reason] for reason in find_reasons(one))


async def _studying(tenant: Tenant) -> dict[uuid.UUID, tuple[Student, list[str]]]:
    statement = (
        tenant.select(Student, Group.name)
        .join(Enrollment, Enrollment.student_id == Student.id)
        .join(Group, Group.id == Enrollment.group_id)
        .where(
            Enrollment.deleted_at.is_(None),
            Enrollment.status.in_(TAKES_PLACE),
            *tenant.visible(Enrollment),
        )
        .order_by(Group.name)
    )
    people: dict[uuid.UUID, tuple[Student, list[str]]] = {}
    for student, group in await tenant.session.exec(statement):
        people.setdefault(student.id, (student, []))[1].append(group)
    return people


async def _contacts(tenant: Tenant) -> dict[uuid.UUID, StudentContact]:
    """The last talk with each of them."""
    statement = (
        select(StudentContact)
        .distinct(StudentContact.student_id)
        .where(StudentContact.created_at >= clock.now() - QUARTER)
        .options(joinedload(StudentContact.created_by).joinedload(Membership.user))
        .order_by(StudentContact.student_id, StudentContact.created_at.desc())
    )
    return {row.student_id: row for row in await tenant.session.exec(statement)}


async def _learnt(tenant: Tenant) -> tuple[RiskCheck | None, Model | None]:
    check = (await tenant.session.exec(select(RiskCheck))).first()
    # It knows of debts: whoever may not see them must not guess them from the order.
    if check is None or check.model is None or not tenant.can(Permission.PAYMENTS_READ):
        return check, None
    return check, Model(**check.model)


async def get_risks(
    tenant: Tenant, branch_id: uuid.UUID | None, *, with_quiet: bool
) -> dict[str, Any]:
    tenant = await in_branch(tenant, branch_id)
    people = await _studying(tenant)
    sees_money = tenant.can(Permission.PAYMENTS_READ)
    facts = await read_facts(tenant, with_money=sees_money)
    contacts = await _contacts(tenant)
    check, model = await _learnt(tenant)

    rows = []
    for student_id, (student, groups) in people.items():
        one = facts.get(student_id, Facts())
        found = find_reasons(one)
        points = sum(POINTS[reason] for reason in found)
        chance = None
        is_listed, is_high = points >= MEDIUM, points >= HIGH
        if model is not None:
            chance = model.chance(one)
            # What is plain to everybody is shown, whatever has been learnt.
            is_listed = chance >= check.listed_from or is_high
            is_high = chance >= check.high_from
        if not is_listed:
            continue
        contact = contacts.get(student_id)
        is_quiet = contact is not None and contact.quiet_until > clock.today()
        rows.append(
            {
                "student": student,
                "phone": student.phone_number,
                "groups": groups,
                "points": points,
                "chance": None if chance is None else round(chance * 100),
                "is_high": is_high,
                "is_quiet": is_quiet,
                "reasons": [
                    {"reason": reason, "value": value}
                    for reason, value in sorted(
                        found.items(), key=lambda item: -POINTS[item[0]]
                    )
                ],
                "contact": contact,
            }
        )
    rows.sort(
        key=lambda row: (-(row["chance"] or 0), -row["points"], row["student"].name)
    )
    shown = [row for row in rows if with_quiet or not row["is_quiet"]]
    return {
        "studying": len(people),
        "high": sum(row["is_high"] for row in rows),
        "medium": sum(not row["is_high"] for row in rows),
        "quiet": sum(row["is_quiet"] for row in rows),
        # How good the list was: of the whole centre, so not for one teacher.
        "check": check if tenant.can(Permission.FINANCE_READ) else None,
        "students": shown[:ROWS],
    }


async def add_contact(
    tenant: Tenant, student: Student, note: str, quiet_until: date
) -> None:
    contact = StudentContact(
        student_id=student.id,
        note=note,
        quiet_until=quiet_until,
        created_by_id=tenant.id,
    )
    await save(tenant.session, contact)
