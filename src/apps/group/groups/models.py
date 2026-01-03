import uuid
from datetime import date, datetime, time
from typing import List, Optional

from sqlmodel import Field, Relationship, SQLModel

from src.apps.branch.models import Branch
from src.apps.course.models import Course
from src.apps.room.models import Room
from src.apps.users.models import Users
from src.core.types import GroupPaymentTypes, WeekDays
from src.db.basemodel import SoftDelete


class Group(SoftDelete, table=True):

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4, primary_key=True, nullable=False, index=True
    )

    name: str = Field(min_length=3, max_length=30, nullable=False, index=True)

    course_id: uuid.UUID = Field(foreign_key="course.id", nullable=False)
    room_id: uuid.UUID = Field(foreign_key="room.id", nullable=False)
    branch_id: uuid.UUID = Field(foreign_key="branch.id", nullable=False)
    author_id: uuid.UUID = Field(foreign_key="users.id", nullable=False)
    teacher_id: uuid.UUID = Field(foreign_key="users.id", nullable=False)

    started_date: date | None = None
    end_date: date | None = None

    payment_type: str = Field(default=GroupPaymentTypes.FREE, nullable=False)
    amount: int = Field(default=0)

    course: Course = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    room: Room = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    branch: Branch = Relationship(sa_relationship_kwargs={"lazy": "selectin"})

    author: Users = Relationship(
        sa_relationship_kwargs={"lazy": "selectin", "foreign_keys": "Group.author_id"}
    )

    teacher: Users = Relationship(
        sa_relationship_kwargs={"lazy": "selectin", "foreign_keys": "Group.teacher_id"}
    )

    times: List["GroupTimes"] = Relationship(
        back_populates="group", sa_relationship_kwargs={"lazy": "selectin"}
    )


class GroupTimes(SoftDelete, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    group_id: uuid.UUID = Field(foreign_key="group.id")
    group: Group = Relationship(back_populates="times")

    start_time: time
    end_time: time
    week_days: str = Field(default=WeekDays.MONDAY, nullable=False)
