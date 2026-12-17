import uuid
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query

from apps.family import service
from apps.family.access import FamilyDependency
from apps.family.schemas import FamilyPage, FamilyStudent
from apps.imports.workbook import Language
from apps.online.gateway import LEAST, MOST
from apps.online.schemas import PayLink
from apps.online.service import pay_links

router = APIRouter()


@router.get("/students", response_model=list[FamilyStudent])
async def list_students(family: FamilyDependency):
    """The person and their children, in all centres."""
    return [
        {"id": student.id, "name": student.name, "centre": centre}
        for student, centre in await family.students()
    ]


@router.get("/students/{student_id}", response_model=FamilyPage)
async def get_student(student_id: uuid.UUID, family: FamilyDependency):
    return await service.get_page(family, student_id)


@router.get("/students/{student_id}/pay-links", response_model=list[PayLink])
async def get_pay_links(
    student_id: uuid.UUID,
    family: FamilyDependency,
    amount: Annotated[Decimal, Query(ge=LEAST, le=MOST, decimal_places=2)],
    language: Language = "uz",
):
    """Where this amount can be paid. Empty: the centre takes no online payments."""
    student = await family.enter(student_id)
    return await pay_links(family.session, student, amount, language)
