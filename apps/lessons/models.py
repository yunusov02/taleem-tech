


import uuid
from sqlmodel import Field
from apps.db.basemodel import SoftDelete


class Lessons(SoftDelete, table=True):
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4, primary_key=True, nullable=False, index=True
    )

    group_id: uuid.UUID = Field(foreign_key="group.id")
    teacher_id: uuid.UUID = Field(foreign_key="users.id")
    author_id: uuid.UUID = Field(foreign_key="users.id")

    gived_teacher: bool = Field(default=False, nullable=False)
    bonus: bool



class Attendance(SoftDelete, table=True):
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4, primary_key=True, nullable=False, index=True
    )

    lesson_id: uuid.UUID
    student_id: uuid.UUID
    here: str
    amount: int
    paid: bool
