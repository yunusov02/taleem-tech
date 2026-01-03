import uuid
from typing import List

from sqlmodel import Field, Relationship

from src.apps.branch.models import Branch
from src.apps.course.models import Course
from src.apps.users.models import Users
from src.core.types import LeadSource, LeadStatus
from src.db.basemodel import SoftDelete


class Leads(SoftDelete, table=True):

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    course_id: uuid.UUID | None = Field(foreign_key="course.id")
    branch_id: uuid.UUID = Field(foreign_key="branch.id")
    author_id: uuid.UUID | None = Field(
        default=None, foreign_key="users.id", nullable=True
    )

    source: str = Field(default=LeadSource.TELEGRAM)
    phone_number: str
    name: str | None = Field(default=None)
    notes: str | None = Field(default=None)

    status: str = Field(default=LeadStatus.NEW)
    invalid: bool = Field(default=False)
    lost: bool = Field(default=False)

    course: Course | None = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    branch: Branch = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    author: Users | None = Relationship(sa_relationship_kwargs={"lazy": "selectin"})

    leadlifecycle: List["LeadLifeCycle"] = Relationship(
        back_populates="lead", sa_relationship_kwargs={"lazy": "selectin"}
    )


class LeadLifeCycle(SoftDelete, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    lead_id: uuid.UUID = Field(foreign_key="leads.id")
    lead: Leads = Relationship(
        back_populates="leadlifecycle", sa_relationship_kwargs={"lazy": "selectin"}
    )

    old_status: str = Field(default=LeadStatus.NEW, nullable=False)
    new_status: str = Field(default=LeadStatus.NEW, nullable=False)
