from apps.db.commands import custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.service import BaseService

from apps.group.models.studentgroup import (
    StudentGroup, 
    DiscountStudentGroup
)

from apps.group.schemas.studentgroup import (
    StudentGroupCreateSchema,
    StudentGroupReadSchema,
    StudentGroupUpdateSchema,

    StudentGroupOnlyReadSchema,

    DiscountStudentGroupCreateSchema,
    DiscountStudentGroupReadSchema,
    DiscountStudentGroupUpdateSchema
)

class StudentGroupService(
    BaseService[
        StudentGroup,
        StudentGroupCreateSchema,
        StudentGroupUpdateSchema
    ]
):
    model = StudentGroup


    @classmethod
    async def get_group_students(
        cls,
        group_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency
    ) -> list[StudentGroup]:
        
        statement = custom_select(StudentGroup, commons, StudentGroup.group_id == group_id)
        studentgroups = await session.exec(statement)
        return studentgroups.all()
        
        


class DiscountStudentGroupService(
    BaseService[
        DiscountStudentGroup,
        DiscountStudentGroupCreateSchema,
        DiscountStudentGroupUpdateSchema
    ]
):
    model = DiscountStudentGroup

