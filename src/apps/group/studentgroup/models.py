import uuid
from datetime import datetime

from sqlmodel import Field, Relationship, UniqueConstraint

from src.apps.group.groups.models import Group
from src.apps.student.models import Student
from src.apps.users.models import Users
from src.db.basemodel import SoftDelete


class StudentGroup(SoftDelete, table=True):
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4, primary_key=True, nullable=False, index=True
    )

    student_id: uuid.UUID = Field(foreign_key="student.id", nullable=False)
    group_id: uuid.UUID = Field(foreign_key="group.id", nullable=False)

    active: bool = Field(default=True, nullable=False)

    author_id: uuid.UUID = Field(foreign_key="users.id")

    student: Student = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    group: Group = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    author: Users = Relationship(sa_relationship_kwargs={"lazy": "selectin"})

    discount: "DiscountStudentGroup" = Relationship(
        back_populates="studentgroup",
        sa_relationship_kwargs={
            "lazy": "selectin",
            "primaryjoin": "and_(StudentGroup.id == DiscountStudentGroup.studentgroup_id, DiscountStudentGroup.deleted_at == None)",
        },
    )

    model_config = {
        "table_args": (
            UniqueConstraint("student_id", "group_id", name="uq_student_group"),
        )
    }


class DiscountStudentGroup(SoftDelete, table=True):
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4, primary_key=True, nullable=False, index=True
    )

    studentgroup_id: uuid.UUID = Field(foreign_key="studentgroup.id")

    studentgroup: StudentGroup = Relationship(
        sa_relationship_kwargs={"lazy": "selectin"}
    )

    amount: int = Field(default=0)

    start_time: datetime | None
    end_time: datetime | None
