import uuid

from sqlalchemy import Index
from sqlmodel import Field

from apps.db.basemodel import CentreOwned, Table, reference


class Door(Table, CentreOwned, table=True):
    """The screen at the entrance of a branch. Whoever has its link can show it."""

    __table_args__ = (Index("uq_door_branch", "branch_id", unique=True),)

    branch_id: uuid.UUID = reference("branch.id", index=False)
    secret: str = Field(max_length=32, nullable=False, unique=True)


class Arrival(Table, CentreOwned, table=True):
    """A student has come, says the door. Whether they were there says the teacher.

    So nothing is charged because of it: the attendance form is only filled in.
    """

    __table_args__ = (
        Index("uq_arrival_lesson", "lesson_id", "student_id", unique=True),
    )

    lesson_id: uuid.UUID = reference("lesson.id", index=False)
    student_id: uuid.UUID = reference("student.id")
