"""Certificates: the numbers, the printed page and the check by QR code."""

import uuid
from collections.abc import Sequence
from typing import Any

from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.tenancy import Tenant
from apps.centre.logo import find_logo
from apps.centre.models import Centre, CentreLogo
from apps.course.models import Course
from apps.crud import one_at_a_time, save
from apps.documents.paper import Paper
from apps.documents.words import Language, say_date
from apps.enrollment.models import Enrollment
from apps.errors import not_found
from apps.group.models import Group
from apps.settings import settings
from apps.student.models import Student
from apps.study.models import Certificate
from apps.study.schemas import CertificateInput, GroupCertificatesInput

BLUE, INK, GREY = (50, 100, 222), (24, 29, 46), (96, 104, 124)


async def issue(tenant: Tenant, data: CertificateInput) -> Certificate:
    student = await tenant.get(Student, data.student_id)
    course_name = data.course_name
    if data.group_id is not None:
        group = await tenant.get(Group, data.group_id)
        course_name = course_name or await _course_of(tenant, group)
    values = {
        "group_id": data.group_id,
        "course_name": course_name,
        "result": data.result,
        "issued_on": data.issued_on or clock.today(),
    }
    (certificate,) = await _write(tenant, [student], values)
    return certificate


async def issue_to_group(
    tenant: Tenant, group: Group, data: GroupCertificatesInput
) -> None:
    """The same for everybody who has finished the course together."""
    wanted = set(data.student_ids)
    statement = (
        select(Student)
        .where(
            Student.id.in_(
                select(Enrollment.student_id).where(
                    Enrollment.group_id == group.id, Enrollment.deleted_at.is_(None)
                )
            ),
            Student.id.in_(wanted),
        )
        .order_by(Student.last_name, Student.first_name, Student.id)
    )
    students = (await tenant.session.exec(statement)).all()
    if len(students) != len(wanted):
        raise not_found("Student")
    values = {
        "group_id": group.id,
        "course_name": await _course_of(tenant, group),
        "result": data.result,
        "issued_on": data.issued_on or clock.today(),
    }
    await _write(tenant, students, values)


async def _course_of(tenant: Tenant, group: Group) -> str:
    return (await tenant.session.get_one(Course, group.course_id)).name


async def _write(
    tenant: Tenant, students: Sequence[Student], values: dict[str, Any]
) -> list[Certificate]:
    session = tenant.session
    await one_at_a_time(session, "certificate-number")
    # The number of a withdrawn certificate is not given to another one.
    last = select(func.max(Certificate.number)).execution_options(include_deleted=True)
    number = await session.scalar(last) or 0
    rows = [
        Certificate(
            **values,
            number=number + index,
            student_id=student.id,
            student_name=student.name,
            created_by_id=tenant.id,
        )
        for index, student in enumerate(students, 1)
    ]
    await save(session, *rows)
    return rows


async def get_certificates(
    session: AsyncSession, student_id: uuid.UUID
) -> Sequence[Certificate]:
    statement = (
        select(Certificate)
        .where(Certificate.student_id == student_id)
        .order_by(Certificate.number.desc())
    )
    return (await session.exec(statement)).all()


def link_to(certificate: Certificate) -> str:
    return f"{settings.PUBLIC_URL}/certificate/{certificate.id}"


def describe(certificate: Certificate) -> dict[str, Any]:
    return {**certificate.model_dump(), "link": link_to(certificate)}


async def check(session: AsyncSession, certificate_id: uuid.UUID) -> dict[str, Any]:
    """For anybody. The id is in the QR code and cannot be guessed."""
    statement = (
        select(Certificate, Centre.name)
        .join(Centre, Centre.id == Certificate.centre_id)
        .where(Certificate.id == certificate_id)
        .execution_options(include_deleted=True)
    )
    row = (await session.exec(statement)).first()
    if row is None:
        raise not_found("Certificate")
    certificate, centre = row
    return {
        **certificate.model_dump(),
        "centre": centre,
        "is_valid": certificate.deleted_at is None,
    }


async def draw(
    tenant: Tenant, certificates: Sequence[Certificate], language: Language
) -> Paper:
    """A page for each: A4 on its side, with room for the stamp and a signature."""
    centre = tenant.centre
    logo = await find_logo(tenant.session, centre.logo_id) if centre.logo_id else None
    paper = _Certificates(language, orientation="landscape", margin=24)
    paper.set_auto_page_break(False)
    for index, certificate in enumerate(certificates):
        if index:
            paper.add_page()
        _draw(paper, centre, logo, certificate)
    return paper


class _Certificates(Paper):
    def footer(self) -> None:
        """Each page is a paper of its own: no numbers."""


def _draw(
    paper: Paper, centre: Centre, logo: CentreLogo | None, certificate: Certificate
) -> None:
    width, height = paper.w, paper.h

    paper.set_draw_color(*BLUE)
    paper.set_line_width(1.2)
    paper.rect(9, 9, width - 18, height - 18)
    paper.set_line_width(0.2)
    paper.rect(11.5, 11.5, width - 23, height - 23)

    paper.set_y(20)
    if logo:
        paper.picture(logo.content, width=46, height=18)
        paper.ln(3)
    paper.set_text_color(*INK)
    paper.line_of(centre.name, bold=True, size=15, align="C", height=8)
    paper.set_y(56)
    paper.set_text_color(*BLUE)
    paper.line_of(paper.say("certificate"), bold=True, size=38, align="C", height=18)
    paper.ln(5)
    paper.set_text_color(*GREY)
    paper.line_of(paper.say("certificate_given"), size=13, align="C", height=8)
    paper.set_text_color(*INK)
    name = certificate.student_name
    size = 30.0
    paper.set_font("Noto", "B", size)
    while paper.get_string_width(name) > paper.epw and size > 14:
        size -= 1
        paper.set_font("Noto", "B", size)
    paper.line_of(name, bold=True, size=size, align="C", height=17)
    paper.ln(1)
    text = paper.say("certificate_for", course=certificate.course_name)
    paper.line_of(text, size=14, align="C", height=8)
    if certificate.result:
        paper.ln(2)
        text = paper.say("certificate_result", result=certificate.result)
        paper.line_of(text, bold=True, size=15, align="C", height=9)

    bottom, size = height - 52, 28
    left = width - paper.r_margin - size
    paper.qr(link_to(certificate), x=left, y=bottom, size=size)
    paper.set_text_color(*GREY)
    paper.set_font("Noto", size=8)
    paper.set_xy(left - 20, bottom + size + 1.5)
    paper.cell(size + 40, 4, paper.say("certificate_check"), align="C")

    paper.set_text_color(*INK)
    paper.set_font("Noto", size=11)
    paper.set_xy(paper.l_margin, bottom + 4)
    paper.cell(80, 6, say_date(certificate.issued_on, paper.language))
    paper.set_xy(paper.l_margin, bottom + 11)
    paper.cell(80, 6, f"№ {certificate.number}")
    paper.set_draw_color(*INK)
    middle = width / 2
    paper.line(middle - 35, bottom + 20, middle + 35, bottom + 20)
    paper.set_xy(middle - 35, bottom + 21.5)
    paper.cell(70, 6, paper.say("director"), align="C")
