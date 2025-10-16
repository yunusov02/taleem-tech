import uuid
from sqlmodel import Field, Relationship
from apps.db.basemodel import SoftDelete

from apps.group.groups.models import Group
from apps.student.models import Student
from apps.users.models import Users

class Lessons(SoftDelete, table=True):
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4, primary_key=True, nullable=False, index=True
    )

    group_id: uuid.UUID = Field(foreign_key="group.id")
    teacher_id: uuid.UUID = Field(foreign_key="users.id")
    author_id: uuid.UUID = Field(foreign_key="users.id")

    gived_teacher: bool = Field(default=False, nullable=False)
    bonus: bool

    group: Group = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    teacher: Users = Relationship(sa_relationship_kwargs={"lazy": "selectin", "foreign_keys": 'Lessons.teacher_id'})
    author: Users = Relationship(sa_relationship_kwargs={"lazy": "selectin", "foreign_keys": 'Lessons.author_id'})   


class LessonStudents(SoftDelete, table=True):
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4, primary_key=True, nullable=False, index=True
    )

    lesson_id: uuid.UUID = Field(foreign_key="lessons.id")
    student_id: uuid.UUID = Field(foreign_key="student.id")
    here: str
    amount: int
    paid: bool

    lesson: Lessons = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    student: Student = Relationship(sa_relationship_kwargs={"lazy": "selectin"}) 

  
