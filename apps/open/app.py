"""The open API: what other programs of a centre read, and the leads they send.

An app of its own, so that it has documents of its own and its shapes do not depend on
what the pages of Tizm need today.
"""

import uuid
from collections.abc import Callable
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import FastAPI, Query, status
from sqlalchemy import Select, or_
from sqlmodel import select

from apps import clock
from apps.auth.permissions import Permission
from apps.branch.models import Branch
from apps.course.models import Course
from apps.crud import PageParameters, matches, paginate
from apps.enrollment.models import Enrollment
from apps.errors import ErrorBody, not_found, register_errors
from apps.group.models import Group
from apps.lessons.models import Lesson
from apps.marketing.campaigns import receive
from apps.marketing.models import Campaign, Lead
from apps.open import reading
from apps.open.access import PER_MINUTE, ProgramDependency, may
from apps.open.schemas import (
    OpenBranch,
    OpenCourse,
    OpenEnrollment,
    OpenGroup,
    OpenLead,
    OpenLeadInput,
    OpenLesson,
    OpenMe,
    OpenPayment,
    OpenStudent,
)
from apps.payments.models import Payment
from apps.schemas import Page
from apps.student.models import Student
from apps.types import EnrollmentStatus, GroupStatus, StudentStatus

OPEN_PREFIX = "/api/open/v1"
P = Permission

open_api = FastAPI(
    title="Tizm: open API",
    version="1",
    description=(
        "Data of one education centre for its own programs. A director makes a key in "
        "Tizm: Settings, Programs. Send it with every request: "
        "`Authorization: Bearer tizm_...`\n\n"
        f"At most {PER_MINUTE} requests a minute for one key. Sums are in so'm, as "
        'strings ("450000.00"). Times are ISO 8601, days are those of Tashkent. '
        "Lists are read in parts: `skip` and `limit` (100 at most), `total` says how "
        "many there are. To keep a copy, ask for `updated_since` or take webhooks.\n\n"
        "Every error has a `code` that does not change and a `message` for people."
    ),
    docs_url="/docs",
    redoc_url=None,
    responses={"4XX": {"model": ErrorBody}, 422: {"model": ErrorBody}},
)
register_errors(open_api)

Since = Annotated[
    datetime | None, Query(description="Only what is new or has changed since then")
]


async def _page(
    program: ProgramDependency,
    page: PageParameters,
    statement: Select,
    show: Callable,
    *order_by: Any,
) -> dict[str, Any]:
    found = await paginate(program.session, statement, page, *order_by)
    found["items"] = await show(program.session, list(found["items"]), program.allowed)
    return found


async def _one(program: ProgramDependency, model: Any, row_id: uuid.UUID) -> Any:
    found = await reading.read_one(program.session, model, row_id, program.allowed)
    if found is None:
        raise not_found(model.__name__)
    return found


def _since(model: Any, moment: datetime | None) -> list:
    if moment is None:
        return []
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=clock.TIMEZONE)
    return [or_(model.created_at >= moment, model.updated_at >= moment)]


def _equal(*pairs: tuple[Any, Any]) -> list:
    return [column == value for column, value in pairs if value is not None]


def _days(column: Any, first: date | None, last: date | None) -> list:
    """Both days are included."""
    found = []
    if first is not None:
        found.append(column >= clock.at(first))
    if last is not None:
        found.append(column < clock.at(last + clock.DAY))
    return found


@open_api.get("/me", tags=["Key"])
async def me(program: ProgramDependency) -> OpenMe:
    """Whose key it is and what it may do: to see that it works."""
    return OpenMe(
        centre={"id": program.centre.id, "name": program.centre.name},
        key=program.key.name,
        permissions=sorted(program.allowed),
    )


# --- the centre -----------------------------------------------------------

GROUPS = [may(P.GROUPS_READ)]


@open_api.get("/branches", tags=["Centre"], dependencies=GROUPS)
async def branches(program: ProgramDependency) -> list[OpenBranch]:
    statement = select(Branch).order_by(Branch.name)
    return (await program.session.exec(statement)).all()


@open_api.get("/courses", tags=["Centre"], dependencies=GROUPS)
async def courses(program: ProgramDependency) -> list[OpenCourse]:
    statement = select(Course).order_by(Course.name)
    return (await program.session.exec(statement)).all()


@open_api.get(
    "/groups", tags=["Groups"], response_model=Page[OpenGroup], dependencies=GROUPS
)
async def groups(
    program: ProgramDependency,
    page: PageParameters,
    status: GroupStatus | None = None,
    branch_id: uuid.UUID | None = None,
    course_id: uuid.UUID | None = None,
):
    statement = reading.groups().where(
        *matches(page.q, Group.name),
        *_equal(
            (Group.status, status),
            (Group.branch_id, branch_id),
            (Group.course_id, course_id),
        ),
    )
    return await _page(
        program, page, statement, reading.show_groups, Group.name, Group.id
    )


@open_api.get(
    "/lessons", tags=["Groups"], response_model=Page[OpenLesson], dependencies=GROUPS
)
async def lessons(
    program: ProgramDependency,
    page: PageParameters,
    group_id: uuid.UUID | None = None,
    day_from: date | None = None,
    day_to: date | None = None,
):
    """By time. Who came is told only to a key that may see students."""
    statement = reading.lessons().where(
        *_equal((Lesson.group_id, group_id)),
        *_days(Lesson.starts_at, day_from, day_to),
    )
    return await _page(
        program, page, statement, reading.show_lessons, Lesson.starts_at, Lesson.id
    )


# --- students -------------------------------------------------------------

STUDENTS = [may(P.STUDENTS_READ)]


@open_api.get(
    "/students",
    tags=["Students"],
    response_model=Page[OpenStudent],
    dependencies=STUDENTS,
)
async def students(
    program: ProgramDependency,
    page: PageParameters,
    status: StudentStatus | None = None,
    branch_id: uuid.UUID | None = None,
    updated_since: Since = None,
):
    """`q` is a part of the name, of the phone number or of the code."""
    statement = reading.students().where(
        *matches(
            page.q,
            Student.first_name + " " + Student.last_name,
            Student.phone_number,
            Student.code,
        ),
        *_equal((Student.status, status), (Student.branch_id, branch_id)),
        *_since(Student, updated_since),
    )
    return await _page(
        program, page, statement, reading.show_students, Student.created_at, Student.id
    )


@open_api.get(
    "/students/{student_id}",
    tags=["Students"],
    response_model=OpenStudent,
    dependencies=STUDENTS,
)
async def student(student_id: uuid.UUID, program: ProgramDependency):
    return await _one(program, Student, student_id)


@open_api.get(
    "/enrollments",
    tags=["Students"],
    response_model=Page[OpenEnrollment],
    dependencies=STUDENTS,
)
async def enrollments(
    program: ProgramDependency,
    page: PageParameters,
    student_id: uuid.UUID | None = None,
    group_id: uuid.UUID | None = None,
    status: EnrollmentStatus | None = None,
    updated_since: Since = None,
):
    """Who studies in which group, and who has studied there."""
    statement = reading.enrollments().where(
        *_equal(
            (Enrollment.student_id, student_id),
            (Enrollment.group_id, group_id),
            (Enrollment.status, status),
        ),
        *_since(Enrollment, updated_since),
    )
    return await _page(
        program,
        page,
        statement,
        reading.show_enrollments,
        Enrollment.created_at,
        Enrollment.id,
    )


@open_api.get(
    "/payments",
    tags=["Payments"],
    response_model=Page[OpenPayment],
    dependencies=[may(P.PAYMENTS_READ)],
)
async def payments(
    program: ProgramDependency,
    page: PageParameters,
    student_id: uuid.UUID | None = None,
    day_from: date | None = None,
    day_to: date | None = None,
):
    """By time. A cancelled payment stays in the list with the status `cancelled`."""
    statement = reading.payments().where(
        *_equal((Payment.student_id, student_id)),
        *_days(Payment.paid_at, day_from, day_to),
    )
    return await _page(
        program, page, statement, reading.show_payments, Payment.paid_at, Payment.id
    )


# --- leads ----------------------------------------------------------------


@open_api.get(
    "/leads",
    tags=["Leads"],
    response_model=Page[OpenLead],
    dependencies=[may(P.LEADS_READ)],
)
async def leads(
    program: ProgramDependency,
    page: PageParameters,
    branch_id: uuid.UUID | None = None,
    updated_since: Since = None,
):
    statement = reading.leads().where(
        *matches(page.q, Lead.name, Lead.phone_number),
        *_equal((Lead.branch_id, branch_id)),
        *_since(Lead, updated_since),
    )
    return await _page(
        program, page, statement, reading.show_leads, Lead.created_at, Lead.id
    )


@open_api.post(
    "/leads",
    tags=["Leads"],
    response_model=OpenLead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[may(P.LEADS_MANAGE)],
)
async def add_lead(data: OpenLeadInput, program: ProgramDependency):
    """From a form on your site or from a bot."""
    session = program.session
    for model, row_id in ((Branch, data.branch_id), (Course, data.course_id)):
        if row_id is not None:
            known = select(model.id).where(model.id == row_id)
            if (await session.exec(known)).first() is None:
                raise not_found(model.__name__)
    campaign = None
    if data.campaign_code:
        known = select(Campaign).where(Campaign.code == data.campaign_code)
        campaign = (await session.exec(known)).first()
        if campaign is None:
            raise not_found("Campaign")
    lead = await receive(
        session,
        name=data.name,
        phone_number=data.phone_number,
        notes=data.notes,
        campaign=campaign,
        branch_id=data.branch_id,
        course_id=data.course_id,
        source=data.source,
    )
    return await _one(program, Lead, lead.id)
