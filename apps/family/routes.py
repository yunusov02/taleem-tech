import uuid

from fastapi import APIRouter

from apps.family import service
from apps.family.access import FamilyDependency
from apps.family.schemas import FamilyPage, FamilyStudent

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
