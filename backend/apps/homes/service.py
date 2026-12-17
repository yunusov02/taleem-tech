"""Homes of students on the map: who has agreed, who may see them, who lives far.

An exact point is shown only to those with the permission `locations.read`. The rest
of the office sees squares of about two kilometres, and only those with several students.
"""

import uuid
from collections import Counter
from collections.abc import Sequence
from datetime import date
from math import asin, cos, radians, sin, sqrt
from typing import Any

from sqlalchemy.orm import joinedload
from sqlmodel import func, or_, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.crud import save
from apps.enrollment.models import Enrollment
from apps.errors import ApiError, ErrorCode, not_found
from apps.family.access import Family
from apps.finance.report import in_branch
from apps.group.models import Group
from apps.group.service import TAKES_PLACE
from apps.homes.models import StudentHome
from apps.homes.schemas import HomeInput, PlaceInput
from apps.student.models import Guardian, Student, StudentGuardian
from apps.types import AgreedAs, StudentStatus

ADULT = 18
HERE = (StudentStatus.ACTIVE, StudentStatus.FROZEN)
EARTH_KM = 6371.0
STEPS = (1, 3, 5, 10)  # km
SQUARE = 0.02  # degrees: 2.2 km to the north, 1.7 km to the east in Tashkent
ENOUGH = 3  # students in a square: fewer could be recognised
MOST = 5000


# --- who may agree --------------------------------------------------------


def _age(birthday: date) -> int:
    today = clock.today()
    had_birthday = (today.month, today.day) >= (birthday.month, birthday.day)
    return today.year - birthday.year - (not had_birthday)


async def _guardians(session: AsyncSession, student_id: uuid.UUID) -> list[Guardian]:
    statement = (
        select(Guardian)
        .join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
        .where(StudentGuardian.student_id == student_id)
    )
    return list((await session.exec(statement)).all())


def needs_parent(student: Student, guardians: Sequence[Guardian]) -> bool:
    """Nobody knows the age: whoever has a parent here is taken for a child."""
    if student.birthday is None:
        return bool(guardians)
    return _age(student.birthday) < ADULT


async def _agree(
    session: AsyncSession,
    student: Student,
    guardian: Guardian | None,
    place: PlaceInput,
    created_by_id: uuid.UUID | None,
) -> None:
    home = await find_home(session, student.id)
    if home is None:
        home = StudentHome(student_id=student.id)
    home.latitude, home.longitude = place.latitude, place.longitude
    home.agreed_by = guardian.full_name if guardian else student.name
    home.agreed_as = AgreedAs.GUARDIAN if guardian else AgreedAs.STUDENT
    home.agreed_at, home.withdrawn_at = clock.now(), None
    home.created_by_id = created_by_id
    await save(session, home)


def erase(home: StudentHome) -> None:
    """The log of changes has never had the point: apps/audit/recorder.py."""
    home.latitude = home.longitude = None
    home.withdrawn_at = clock.now()


async def find_home(session: AsyncSession, student_id: uuid.UUID) -> StudentHome | None:
    statement = (
        select(StudentHome)
        .where(StudentHome.student_id == student_id)
        .options(joinedload(StudentHome.created_by).joinedload(Membership.user))
        .execution_options(populate_existing=True)
    )
    return (await session.exec(statement)).first()


async def forget(session: AsyncSession, student_id: uuid.UUID) -> None:
    """They have changed their mind, or are not a student any more."""
    home = await find_home(session, student_id)
    if home is not None and home.withdrawn_at is None:
        erase(home)
        await save(session, home)


async def forget_former(session: AsyncSession) -> None:
    """Every night. Whoever does not study here any more has no point on the map."""
    statement = (
        select(StudentHome)
        .join(Student, Student.id == StudentHome.student_id)
        .where(
            StudentHome.withdrawn_at.is_(None),
            or_(Student.status.not_in(HERE), Student.deleted_at.is_not(None)),
        )
        .execution_options(include_deleted=True)
    )
    for home in (await session.exec(statement)).all():
        erase(home)
    await save(session)


# --- the office -----------------------------------------------------------


async def get_home(tenant: Tenant, student: Student) -> dict[str, Any]:
    home = await find_home(tenant.session, student.id)
    guardians = await _guardians(tenant.session, student.id)
    shown = None
    if home is not None:
        shown = {
            **home.model_dump(),
            "created_by": home.created_by,
        }
        if not tenant.can(Permission.LOCATIONS_READ):
            shown |= {"latitude": None, "longitude": None}
    return {"home": shown, "needs_parent": needs_parent(student, guardians)}


async def set_home(tenant: Tenant, student: Student, data: HomeInput) -> None:
    guardians = await _guardians(tenant.session, student.id)
    if data.guardian_id is None:
        if needs_parent(student, guardians):
            raise ApiError(ErrorCode.PARENT_NEEDED)
        guardian = None
    else:
        found = (row for row in guardians if row.id == data.guardian_id)
        guardian = next(found, None)
        if guardian is None:
            raise not_found("Guardian")
    await _agree(tenant.session, student, guardian, data, tenant.id)


# --- the family -----------------------------------------------------------


async def _person(family: Family, student: Student) -> tuple[Guardian | None, bool]:
    """Whose phone it is: which parent's, and may this person agree?"""
    guardians = await _guardians(family.session, student.id)
    for guardian in guardians:
        if guardian.phone_number == family.phone_number:
            return guardian, True
    return None, not needs_parent(student, guardians)


async def get_family_home(family: Family, student_id: uuid.UUID) -> dict[str, Any]:
    student = await family.enter(student_id)
    _, can_agree = await _person(family, student)
    home = await find_home(family.session, student.id)
    if home is not None and home.withdrawn_at is not None:
        home = None
    return {
        "latitude": home and home.latitude,
        "longitude": home and home.longitude,
        "agreed_by": home and home.agreed_by,
        "agreed_at": home and home.agreed_at,
        "can_agree": can_agree,
        "branch": await family.session.get_one(Branch, student.branch_id),
    }


async def send_family_home(
    family: Family, student_id: uuid.UUID, place: PlaceInput
) -> None:
    student = await family.enter(student_id)
    guardian, can_agree = await _person(family, student)
    if not can_agree:
        raise ApiError(ErrorCode.PARENT_NEEDED)
    await _agree(family.session, student, guardian, place, None)


# --- the map --------------------------------------------------------------


def distance_km(one: Any, other: Any) -> float:
    """In a straight line. The way there is longer."""
    north, south = radians(one.latitude), radians(other.latitude)
    east = radians(other.longitude - one.longitude) / 2
    half = (south - north) / 2
    part = sin(half) ** 2 + cos(north) * cos(south) * sin(east) ** 2
    return 2 * EARTH_KM * asin(sqrt(part))


def _group_distances(distances: Sequence[float]) -> list[dict[str, Any]]:
    rows, before = [], 0.0
    for step in (*STEPS, None):
        end = float("inf") if step is None else float(step)
        count = sum(before <= distance < end for distance in distances)
        rows.append({"up_to_km": step, "students": count})
        before = end
    return rows


def _square(home: StudentHome) -> tuple[int, int]:
    return round(home.latitude / SQUARE), round(home.longitude / SQUARE)


async def get_map(
    tenant: Tenant, branch_id: uuid.UUID | None, group_id: uuid.UUID | None
) -> dict[str, Any]:
    await tenant.check((Group, group_id))
    branches = (
        await tenant.session.exec(tenant.select(Branch).order_by(Branch.name))
    ).all()
    tenant = await in_branch(tenant, branch_id)
    here = [Student.status.in_(HERE), *tenant.visible(Student)]
    if group_id is not None:
        members = select(Enrollment.student_id).where(
            Enrollment.group_id == group_id,
            Enrollment.status.in_(TAKES_PLACE),
            Enrollment.deleted_at.is_(None),
        )
        here.append(Student.id.in_(members))
    total = await tenant.session.scalar(
        select(func.count())
        .select_from(Student)
        .where(Student.deleted_at.is_(None), *here)
    )
    statement = (
        select(Student, StudentHome)
        .join(StudentHome, StudentHome.student_id == Student.id)
        .where(StudentHome.withdrawn_at.is_(None), *here)
        .order_by(Student.last_name, Student.first_name, Student.id)
        .limit(MOST)
    )
    rows = (await tenant.session.exec(statement)).all()

    places = {row.id: row for row in branches if row.latitude is not None}
    names = {row.id: {"id": row.id, "name": row.name} for row in branches}
    students, distances = [], []
    for student, home in rows:
        own = places.get(student.branch_id)
        distance = distance_km(home, own) if own else None
        nearest = min(
            places.values(), key=lambda row: distance_km(home, row), default=None
        )
        closer = None
        if own and nearest is not own and distance_km(home, nearest) < distance:
            closer = names[nearest.id]
        if distance is not None:
            distances.append(distance)
        students.append(
            {
                "id": student.id,
                "name": student.name,
                "latitude": home.latitude,
                "longitude": home.longitude,
                "branch": names[student.branch_id],
                "distance_km": None if distance is None else round(distance, 1),
                "closer": closer,
            }
        )

    is_exact = tenant.can(Permission.LOCATIONS_READ)
    if not is_exact and len(distances) < ENOUGH:
        distances = []  # of one student it would say almost everything
    squares = Counter(_square(home) for _, home in rows)
    shown = {} if is_exact else {k: n for k, n in squares.items() if n >= ENOUGH}
    return {
        "students_total": total,
        "located": len(rows),
        "average_km": (
            round(sum(distances) / len(distances), 1) if distances else None
        ),
        "closer_elsewhere": sum(row["closer"] is not None for row in students),
        "distances": _group_distances(distances) if distances else [],
        "branches": branches,
        "is_exact": is_exact,
        "students": students if is_exact else [],
        "areas": [
            {"latitude": north * SQUARE, "longitude": east * SQUARE, "students": n}
            for (north, east), n in sorted(shown.items())
        ],
        "alone": 0 if is_exact else len(rows) - sum(shown.values()),
    }
