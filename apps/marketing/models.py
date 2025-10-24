import uuid
from apps.branch.models import Branch
from apps.course.models import Course
from apps.db.basemodel import SoftDelete

from sqlmodel import Field, Relationship

from apps.types import LeadSource, LeadStatus
from apps.users.models import Users


class Leads(SoftDelete, table=True):

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    course_id: uuid.UUID = Field(foreign_key="course.id")
    course: Course = Relationship(sa_relationship_kwargs={"lazy": "selectin"})

    branch_id: uuid.UUID = Field(foreign_key="branch.id")
    branch: Branch = Relationship(sa_relationship_kwargs={"lazy": "selectin"})

    status: str = Field(default=LeadStatus.NEW)
    source: str = Field(default=LeadSource.TELEGRAM)

    phone_number: str
    notes: str

    author_id: uuid.UUID | None = Field(
        default=None, foreign_key="users.id", nullable=True
    )
    author: Users | None = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
