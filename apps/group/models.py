import uuid
from typing import List, Optional
from datetime import datetime
from sqlmodel import Field, Relationship, SQLModel
from apps.db.basemodel import SoftDelete

from apps.branch.models import Branch
from apps.room.models import Room
from apps.users.models import Users
from apps.course.models import Course


class Group(SoftDelete, table=True):

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(min_length=3, max_length=30, nullable=False, index=True)

    course_id: uuid.UUID = Field(foreign_key="course.id")
    room_id: uuid.UUID = Field(foreign_key="room.id")
    branch_id: uuid.UUID = Field(foreign_key="branch.id")
    author: uuid.UUID = Field(foreign_key="users.id")
    teacher: uuid.UUID = Field(foreign_key="users.id")

    course: Course = Relationship(sa_relationship_kwargs={'lazy': 'selectin'})
    room: Room = Relationship(sa_relationship_kwargs={'lazy': 'selectin'})
    branch: Branch = Relationship(sa_relationship_kwargs={'lazy': 'selectin'})
    author: Users = Relationship(sa_relationship_kwargs={'lazy': 'selectin'})
    teacher: Users = Relationship(sa_relationship_kwargs={'lazy': 'selectin'})


    started_date: datetime | None = None
    end_date: datetime | None = None

    times: List["GroupTimes"] = Relationship(back_populates="group")



class GroupTimes(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    group_id: uuid.UUID = Field(foreign_key="group.id")
    group: Group = Relationship(back_populates="times")

    start_time: datetime | None = None
    end_time: datetime | None = None
    week_days: int = Field(nullable=False)

