import uuid
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query

from apps.coins import service as coins
from apps.coins.schemas import FamilyCoins, OrderInput
from apps.crud import save
from apps.family import service
from apps.family.access import FamilyDependency
from apps.family.schemas import FamilyPage, FamilyStudent
from apps.imports.workbook import Language
from apps.online.gateway import LEAST, MOST
from apps.online.schemas import PayLink
from apps.online.service import pay_links
from apps.study.progress import get_family_study
from apps.study.schemas import FamilyStudy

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


@router.get("/students/{student_id}/study", response_model=FamilyStudy)
async def get_study(student_id: uuid.UUID, family: FamilyDependency):
    """Grades, homework, exams and materials."""
    return await get_family_study(family, student_id)


@router.get("/students/{student_id}/coins", response_model=FamilyCoins)
async def get_coins(student_id: uuid.UUID, family: FamilyDependency):
    """The coins and what they can be spent on."""
    return await service.get_shop(family, student_id)


@router.post("/students/{student_id}/prize-orders", response_model=FamilyCoins)
async def order_prize(
    student_id: uuid.UUID, data: OrderInput, family: FamilyDependency
):
    """The prize is handed over at the desk."""
    student = await family.enter(student_id)
    await coins.order(family.session, student, data.prize_id)
    await save(family.session)
    return await service.get_shop(family, student_id)


@router.post(
    "/students/{student_id}/prize-orders/{order_id}/cancel", response_model=FamilyCoins
)
async def cancel_order(
    student_id: uuid.UUID, order_id: uuid.UUID, family: FamilyDependency
):
    student = await family.enter(student_id)
    await coins.cancel_own(family.session, student, order_id)
    await save(family.session)
    return await service.get_shop(family, student_id)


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
