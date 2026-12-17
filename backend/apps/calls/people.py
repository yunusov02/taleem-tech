"""Whose number is it?"""

import re
import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import Any

from sqlmodel import func, or_, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.calls.models import PhoneCall
from apps.calls.schemas import CallPerson, LiveCall, LiveLead, LiveStudent
from apps.course.models import Course
from apps.enrollment.models import Enrollment
from apps.group.models import Group
from apps.group.service import TAKES_PLACE
from apps.hiring.models import Candidate
from apps.marketing.models import Lead, LeadStage
from apps.payments.billing import balance_of
from apps.schemas import Reference
from apps.student.models import Guardian, Student, StudentGuardian
from apps.types import CallerKind, LeadStageKind, StudentStatus
from apps.users.models import User

MOST_FOUND = 200


def _of_students(statement: Any) -> Any:
    """With the parents: a child often has no number."""
    return statement.outerjoin(
        StudentGuardian, StudentGuardian.student_id == Student.id
    ).outerjoin(
        Guardian,
        (Guardian.id == StudentGuardian.guardian_id) & Guardian.deleted_at.is_(None),
    )


# --- for the telephone service: nobody is asking --------------------------


async def is_known(
    session: AsyncSession, phone_number: str
) -> tuple[bool, uuid.UUID | None]:
    """And in which branch, if it is somebody who studies or wants to."""
    students = (
        _of_students(select(Student.branch_id))
        .where(
            or_(
                Student.phone_number == phone_number,
                Guardian.phone_number == phone_number,
            )
        )
        .order_by(Student.status != StudentStatus.ACTIVE, Student.created_at)
    )
    leads = (
        select(Lead.branch_id)
        .join(LeadStage, LeadStage.id == Lead.stage_id)
        .where(Lead.phone_number == phone_number, LeadStage.kind == LeadStageKind.OPEN)
        .order_by(Lead.created_at)
    )
    for statement in (students, leads):
        branch_id = (await session.exec(statement.limit(1))).first()
        if branch_id is not None:
            return True, branch_id
    colleagues = (
        select(Membership.id)
        .join(User, User.id == Membership.user_id)
        .where(User.phone_number == phone_number)
    )
    candidates = select(Candidate.id).where(Candidate.phone_number == phone_number)
    for statement in (colleagues, candidates):
        if (await session.exec(statement.limit(1))).first() is not None:
            return True, None
    return False, None


async def names_of(session: AsyncSession, numbers: set[str]) -> dict[str, str]:
    """For a message to the office."""
    leads = select(Lead.phone_number, Lead.name).where(
        Lead.phone_number.in_(numbers), Lead.name.is_not(None)
    )
    names = dict((await session.exec(leads.order_by(Lead.created_at))).all())
    students = select(Student).where(Student.phone_number.in_(numbers))
    for student in await session.exec(students):
        names[student.phone_number] = student.name
    guardians = select(Guardian).where(Guardian.phone_number.in_(numbers))
    for guardian in await session.exec(guardians):
        names[guardian.phone_number] = guardian.full_name
    return names


# --- for those who look at calls ------------------------------------------


async def recognise(
    tenant: Tenant, numbers: Iterable[str | None]
) -> dict[str, CallPerson]:
    """Only people whom this reader may see. A parent comes before their child."""
    unknown = set(filter(None, numbers))
    found: dict[str, CallPerson] = {}
    if unknown and tenant.can(Permission.STUDENTS_READ):
        for number, person in (await _students(tenant, unknown)).items():
            found[number] = person
    unknown -= found.keys()
    if unknown and tenant.can(Permission.LEADS_READ):
        leads = (
            tenant.select(Lead)
            .where(Lead.phone_number.in_(unknown))
            .order_by(Lead.created_at.desc())
            .limit(MOST_FOUND)
        )
        for lead in await tenant.session.exec(leads):
            person = CallPerson(kind=CallerKind.LEAD, name=lead.name, lead_id=lead.id)
            found.setdefault(lead.phone_number, person)
    unknown -= found.keys()
    if unknown:
        colleagues = (
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(User.phone_number.in_(unknown), Membership.deleted_at.is_(None))
        )
        for user in await tenant.session.exec(colleagues):
            found[user.phone_number] = CallPerson(kind=CallerKind.STAFF, name=str(user))
    return found


async def _students(tenant: Tenant, numbers: set[str]) -> dict[str, CallPerson]:
    statement = (
        _of_students(tenant.select(Student, Guardian))
        .where(
            or_(Student.phone_number.in_(numbers), Guardian.phone_number.in_(numbers))
        )
        .order_by(Student.status != StudentStatus.ACTIVE, Student.first_name)
        .limit(MOST_FOUND)
    )
    themselves: dict[str, CallPerson] = {}
    parents: dict[str, CallPerson] = {}
    for student, guardian in await tenant.session.exec(statement):
        child = Reference(id=student.id, name=student.name)
        if student.phone_number in numbers:
            person = CallPerson(
                kind=CallerKind.STUDENT, name=student.name, students=[child]
            )
            themselves.setdefault(student.phone_number, person)
        if guardian is not None and guardian.phone_number in numbers:
            parent = parents.setdefault(
                guardian.phone_number,
                CallPerson(kind=CallerKind.GUARDIAN, name=guardian.full_name),
            )
            parent.students.append(child)
    return themselves | parents


async def describe(tenant: Tenant, calls: Sequence[PhoneCall]) -> list[dict[str, Any]]:
    """`member` with `user` has to be loaded."""
    people = await recognise(tenant, (call.phone_number for call in calls))
    return [
        {
            **call.model_dump(),
            "member": call.member,
            "person": people.get(call.phone_number or ""),
        }
        for call in calls
    ]


async def describe_live(tenant: Tenant, calls: Sequence[PhoneCall]) -> list[LiveCall]:
    if not calls:
        return []
    rows = [LiveCall.model_validate(row) for row in await describe(tenant, calls)]
    people = [row.person for row in rows if row.person is not None]
    students = await _live_students(
        tenant, {child.id for person in people for child in person.students}
    )
    leads = await _live_leads(tenant, {person.lead_id for person in people} - {None})
    for row in rows:
        if row.person is not None:
            row.students = [students[child.id] for child in row.person.students]
            row.lead = leads.get(row.person.lead_id)
    return rows


async def _live_students(
    tenant: Tenant, ids: set[uuid.UUID]
) -> dict[uuid.UUID, LiveStudent]:
    if not ids:
        return {}
    groups: dict[uuid.UUID, list[str]] = defaultdict(list)
    if tenant.can(Permission.GROUPS_READ):
        studying = (
            select(Enrollment.student_id, Group.name)
            .join(Group, Group.id == Enrollment.group_id)
            .where(
                Enrollment.student_id.in_(ids),
                Enrollment.deleted_at.is_(None),
                Enrollment.status.in_(TAKES_PLACE),
                *tenant.visible(Enrollment),
            )
            .order_by(Group.name)
        )
        for student_id, name in await tenant.session.exec(studying):
            groups[student_id].append(name)
    statement = select(Student, balance_of(Student.id)).where(Student.id.in_(ids))
    sees_money = tenant.can(Permission.PAYMENTS_READ)
    return {
        student.id: LiveStudent(
            id=student.id,
            name=student.name,
            groups=groups[student.id],
            balance=balance if sees_money else None,
        )
        for student, balance in await tenant.session.exec(statement)
    }


async def _live_leads(tenant: Tenant, ids: set[uuid.UUID]) -> dict[Any, LiveLead]:
    if not ids:
        return {}
    statement = (
        select(Lead.id, LeadStage.name, Course.name, Lead.notes)
        .join(LeadStage, LeadStage.id == Lead.stage_id)
        .outerjoin(Course, Course.id == Lead.course_id)
        .where(Lead.id.in_(ids))
    )
    return {
        lead_id: LiveLead(id=lead_id, stage=stage, course=course, notes=notes)
        for lead_id, stage, course, notes in await tenant.session.exec(statement)
    }


async def numbers_of_student(tenant: Tenant, student_id: uuid.UUID) -> Any:
    """Their own and those of the parents, for the calls on their page."""
    student = await tenant.get(Student, student_id)
    parents = (
        select(Guardian.phone_number)
        .join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
        .where(StudentGuardian.student_id == student.id, Guardian.deleted_at.is_(None))
    )
    return or_(
        PhoneCall.phone_number == student.phone_number,
        PhoneCall.phone_number.in_(parents),
    )


def matches(tenant: Tenant, words: str) -> Any:
    """Calls with such a number, or of people with such a name."""
    digits = re.sub(r"[\s()+-]", "", words)
    if digits.isdecimal():
        return PhoneCall.phone_number.contains(digits)
    places = []
    if tenant.can(Permission.STUDENTS_READ):
        full_name = func.concat(Student.first_name, " ", Student.last_name)
        students = tenant.select(Student).where(
            Student.deleted_at.is_(None), full_name.icontains(words, autoescape=True)
        )
        parents = (
            select(Guardian.phone_number)
            .join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
            .join(Student, Student.id == StudentGuardian.student_id)
            .where(
                Guardian.deleted_at.is_(None),
                Student.deleted_at.is_(None),
                *tenant.visible(Student),
                Guardian.full_name.icontains(words, autoescape=True),
            )
        )
        places += [students.with_only_columns(Student.phone_number), parents]
    if tenant.can(Permission.LEADS_READ):
        leads = tenant.select(Lead).where(
            Lead.deleted_at.is_(None), Lead.name.icontains(words, autoescape=True)
        )
        places.append(leads.with_only_columns(Lead.phone_number))
    return or_(False, *(PhoneCall.phone_number.in_(place) for place in places))
