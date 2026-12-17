import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, status
from sqlalchemy.orm import joinedload

from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, TenantDependency, can, owned
from apps.crud import PageParameters, apply, matches, paginate, save, soft_delete
from apps.db.session import SessionDependency
from apps.documents.paper import FILE, answer
from apps.documents.words import Language
from apps.errors import ApiError, ErrorCode, not_found
from apps.group.models import Group
from apps.lessons.models import Lesson
from apps.schemas import Page
from apps.student.models import Student
from apps.study import certificates as papers
from apps.study import report, service
from apps.study.models import Certificate, Exam, Material
from apps.study.progress import get_progress
from apps.study.schemas import (
    CertificateCheck,
    CertificateInput,
    CertificateRead,
    ExamDetail,
    ExamInput,
    ExamRead,
    ExamUpdate,
    GroupCertificatesInput,
    HomeworkInput,
    HomeworkMarksInput,
    LessonStudy,
    MaterialInput,
    MaterialRead,
    MaterialUpdate,
    Progress,
    ResultsInput,
)

lesson_study = APIRouter()
exams = APIRouter()
materials = APIRouter()
progress = APIRouter(dependencies=[can(Permission.STUDENTS_READ)])
certificates = APIRouter()
group_certificates = APIRouter()
certificate_checks = APIRouter()

READ = can(Permission.GROUPS_READ)
TEACH = can(Permission.ATTENDANCE_MARK)
EXAMINE = can(Permission.ATTENDANCE_MARK, Permission.GROUPS_MANAGE)
# Not enough alone: service.py also looks at whose material it is.
MATERIALS = can(
    Permission.COURSES_MANAGE, Permission.ATTENDANCE_MARK, Permission.GROUPS_MANAGE
)
STUDENTS_READ = can(Permission.STUDENTS_READ)
STUDENTS_MANAGE = can(Permission.STUDENTS_MANAGE)

OwnedLesson = Annotated[Lesson, owned(Lesson, "lesson_id")]
OwnedGroup = Annotated[Group, owned(Group, "group_id")]
OwnedExam = Annotated[Exam, owned(Exam, "exam_id")]
OwnedMaterial = Annotated[Material, owned(Material, "material_id")]
OwnedStudent = Annotated[Student, owned(Student, "student_id")]
OwnedCertificate = Annotated[Certificate, owned(Certificate, "certificate_id")]


# --- homework -------------------------------------------------------------


@lesson_study.get("/{lesson_id}/study", response_model=LessonStudy, dependencies=[READ])
async def get_lesson_study(lesson: OwnedLesson, tenant: TenantDependency):
    """The plan of the course, the homework, and the homework to check now."""
    return await service.get_lesson_study(tenant, lesson)


@lesson_study.put(
    "/{lesson_id}/homework", response_model=LessonStudy, dependencies=[TEACH]
)
async def set_homework(
    lesson: OwnedLesson, data: HomeworkInput, tenant: TenantDependency
):
    await service.set_homework(tenant, lesson, data)
    return await service.get_lesson_study(tenant, lesson)


@lesson_study.delete(
    "/{lesson_id}/homework", response_model=LessonStudy, dependencies=[TEACH]
)
async def remove_homework(lesson: OwnedLesson, tenant: TenantDependency):
    await service.remove_homework(tenant, lesson)
    return await service.get_lesson_study(tenant, lesson)


@lesson_study.put(
    "/{lesson_id}/homework-check", response_model=LessonStudy, dependencies=[TEACH]
)
async def check_homework(
    lesson: OwnedLesson, data: HomeworkMarksInput, tenant: TenantDependency
):
    """Who has done what was given before this lesson."""
    await service.check_homework(tenant, lesson, data)
    return await service.get_lesson_study(tenant, lesson)


# --- exams ----------------------------------------------------------------


@exams.get("", response_model=Page[ExamRead], dependencies=[READ])
async def list_exams(
    tenant: TenantDependency, page: PageParameters, group_id: uuid.UUID | None = None
):
    """The newest first."""
    statement = (
        tenant.select(Exam, *service.exam_numbers())
        .where(*matches(page.q, Exam.name))
        .options(joinedload(Exam.group))
    )
    if group_id is not None:
        statement = statement.where(Exam.group_id == group_id)
    result = await paginate(
        tenant.session, statement, page, Exam.held_on.desc(), Exam.id
    )
    items = [service.describe_exam(*row) for row in result["items"]]
    return {"items": items, "total": result["total"]}


@exams.get("/{exam_id}", response_model=ExamDetail, dependencies=[READ])
async def get_exam(exam: OwnedExam, tenant: TenantDependency):
    """With everybody who was in the group on that day."""
    return await service.get_exam(tenant, exam.id)


@exams.post(
    "",
    response_model=ExamDetail,
    status_code=status.HTTP_201_CREATED,
    dependencies=[EXAMINE],
)
async def create_exam(data: ExamInput, tenant: TenantDependency):
    exam = await service.create_exam(tenant, data)
    return await service.get_exam(tenant, exam.id)


@exams.patch("/{exam_id}", response_model=ExamDetail, dependencies=[EXAMINE])
async def update_exam(exam: OwnedExam, data: ExamUpdate, tenant: TenantDependency):
    """The scale stays: the results were counted with it."""
    apply(exam, data)
    await save(tenant.session, exam)
    return await service.get_exam(tenant, exam.id)


@exams.put("/{exam_id}/results", response_model=ExamDetail, dependencies=[EXAMINE])
async def set_results(exam: OwnedExam, data: ResultsInput, tenant: TenantDependency):
    """The server counts the score and the level from the parts."""
    await service.set_results(tenant, exam, data)
    return await service.get_exam(tenant, exam.id)


@exams.delete(
    "/{exam_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[EXAMINE]
)
async def delete_exam(exam: OwnedExam, tenant: TenantDependency) -> None:
    await soft_delete(tenant.session, exam)


# --- materials ------------------------------------------------------------


@materials.get("", response_model=list[MaterialRead], dependencies=[EVERYBODY])
async def list_materials(
    tenant: TenantDependency,
    course_id: uuid.UUID | None = None,
    group_id: uuid.UUID | None = None,
):
    """Of a course, or of a group: then with those of its course."""
    if (course_id is None) == (group_id is None):
        raise ApiError(ErrorCode.BAD_REQUEST)
    return await service.get_materials(tenant, course_id, group_id)


async def _material(tenant: TenantDependency, material_id: uuid.UUID) -> Material:
    with_topic = joinedload(Material.topic)
    return await tenant.get(Material, material_id, with_topic, fresh=True)


@materials.post(
    "",
    response_model=MaterialRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MATERIALS],
)
async def create_material(data: MaterialInput, tenant: TenantDependency):
    material = await service.create_material(tenant, data)
    return await _material(tenant, material.id)


@materials.patch(
    "/{material_id}",
    response_model=MaterialRead,
    dependencies=[MATERIALS],
)
async def update_material(
    material: OwnedMaterial, data: MaterialUpdate, tenant: TenantDependency
):
    await service.check_change(tenant, material, data.topic_id)
    apply(material, data)
    await save(tenant.session, material)
    return await _material(tenant, material.id)


@materials.delete(
    "/{material_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[MATERIALS],
)
async def delete_material(material: OwnedMaterial, tenant: TenantDependency) -> None:
    await service.check_change(tenant, material)
    await soft_delete(tenant.session, material)


# --- progress -------------------------------------------------------------


@progress.get("/{student_id}/progress", response_model=Progress)
async def get_student_progress(
    student: OwnedStudent,
    tenant: TenantDependency,
    day_from: date | None = None,
    day_to: date | None = None,
):
    """The last three months, unless other days are asked for."""
    return await get_progress(
        tenant.session,
        student.id,
        day_from,
        day_to,
        lessons=tenant.visible(Lesson),
        exams=tenant.visible(Exam),
    )


@progress.get("/{student_id}/progress/file", **FILE)
async def print_progress(
    student: OwnedStudent,
    tenant: TenantDependency,
    day_from: date | None = None,
    day_to: date | None = None,
    language: Language = "uz",
):
    found = await get_student_progress(student, tenant, day_from, day_to)
    paper = report.draw(tenant, student, found, language)
    return answer(paper, f"natijalar-{student.code}")


# --- certificates ---------------------------------------------------------


@certificates.get(
    "", response_model=Page[CertificateRead], dependencies=[STUDENTS_READ]
)
async def list_certificates(
    tenant: TenantDependency,
    page: PageParameters,
    student_id: uuid.UUID | None = None,
    group_id: uuid.UUID | None = None,
):
    statement = tenant.select(Certificate).where(
        *matches(page.q, Certificate.student_name, Certificate.course_name)
    )
    if student_id is not None:
        statement = statement.where(Certificate.student_id == student_id)
    if group_id is not None:
        statement = statement.where(Certificate.group_id == group_id)
    result = await paginate(tenant.session, statement, page, Certificate.number.desc())
    items = [papers.describe(row) for row in result["items"]]
    return {"items": items, "total": result["total"]}


@certificates.post(
    "",
    response_model=CertificateRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[STUDENTS_MANAGE],
)
async def issue_certificate(data: CertificateInput, tenant: TenantDependency):
    return papers.describe(await papers.issue(tenant, data))


@certificates.get("/{certificate_id}/file", dependencies=[STUDENTS_READ], **FILE)
async def print_certificate(
    certificate: OwnedCertificate,
    tenant: TenantDependency,
    language: Language = "uz",
):
    paper = await papers.draw(tenant, [certificate], language)
    return answer(paper, f"sertifikat-{certificate.number}")


@certificates.delete(
    "/{certificate_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[STUDENTS_MANAGE],
)
async def withdraw_certificate(
    certificate: OwnedCertificate, tenant: TenantDependency
) -> None:
    """Whoever reads its QR code is told that it is not valid any more."""
    await soft_delete(tenant.session, certificate)


@group_certificates.post(
    "/{group_id}/certificates",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[STUDENTS_MANAGE],
)
async def issue_to_group(
    group: OwnedGroup, data: GroupCertificatesInput, tenant: TenantDependency
) -> None:
    await papers.issue_to_group(tenant, group, data)


@group_certificates.get(
    "/{group_id}/certificates", dependencies=[STUDENTS_READ], **FILE
)
async def print_for_group(
    group: OwnedGroup, tenant: TenantDependency, language: Language = "uz"
):
    """All that the group has been given, one on a page."""
    statement = (
        tenant.select(Certificate)
        .where(Certificate.group_id == group.id)
        .order_by(Certificate.number)
    )
    rows = (await tenant.session.exec(statement)).all()
    if not rows:
        raise not_found("Certificate")
    return answer(await papers.draw(tenant, rows, language), "sertifikatlar")


# Without a token: it is for whoever is shown the paper.
@certificate_checks.get("/{certificate_id}", response_model=CertificateCheck)
async def check_certificate(certificate_id: uuid.UUID, session: SessionDependency):
    return await papers.check(session, certificate_id)
