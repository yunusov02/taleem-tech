from decimal import Decimal
import uuid
from typing import List, Optional
from datetime import date
from sqlmodel import Field, Relationship
from apps.db.basemodel import SoftDelete

from apps.group.groups.models import Group
from apps.student.models import Student
from apps.users.models import Users
from apps.course.models import Curriculum
from apps.types import AttendanceType


class Lessons(SoftDelete, table=True):
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4, primary_key=True, nullable=False, index=True
    )

    group_id: Optional[uuid.UUID] = Field(default=None, foreign_key="group.id")
    teacher_id: Optional[uuid.UUID] = Field(default=None, foreign_key="users.id")
    author_id: Optional[uuid.UUID] = Field(default=None, foreign_key="users.id")
    curriculum_id: Optional[uuid.UUID] = Field(default=None, foreign_key="curriculum.id")

    bonus: bool = False
    lesson_date: Optional[date] = Field(default_factory=date.today, nullable=True)
    made: bool = Field(default=False, nullable=False)

    curriculum: Curriculum = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    group: Group = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    teacher: Users = Relationship(
        sa_relationship_kwargs={
            "lazy": "selectin",
            "foreign_keys": "Lessons.teacher_id",
        }
    )
    author: Users = Relationship(
        sa_relationship_kwargs={
            "lazy": "selectin", 
            "foreign_keys": "Lessons.author_id"
        }
    )

    lesson_students: List["LessonStudents"] = Relationship(
        back_populates="lesson", 
        sa_relationship_kwargs={"lazy": "selectin"}
    )



class LessonStudents(SoftDelete, table=True):
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4, primary_key=True, nullable=False, index=True
    )

    lesson_id: uuid.UUID = Field(foreign_key="lessons.id")
    student_id: uuid.UUID = Field(foreign_key="student.id")

    here: str = Field(default=AttendanceType.HERE)

    amount: Decimal = Field(default=0)
    paid: bool = False
    gived_teacher: bool = False

    lesson: Lessons = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    student: Student = Relationship(sa_relationship_kwargs={"lazy": "selectin"})


