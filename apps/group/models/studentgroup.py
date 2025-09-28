from datetime import datetime
import uuid

from sqlmodel import Field, Relationship
from apps.db.basemodel import SoftDelete


class StudentGroup(SoftDelete, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, nullable=False, index=True)
    
    student_id: uuid.UUID = Field(foreign_key="students.id", nullable=False)
    group_id: uuid.UUID = Field(foreign_key="group.id", nullable=False)

    active: bool = Field(default=True, nullable=False)

    author_id: uuid.UUID = Field(foreign_key="users.id") 




class DiscountStudentGroup(SoftDelete, table=True):
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4, primary_key=True, nullable=False, index=True
    )

    studentgroup_id: uuid.UUID = Field(foreign_key="studentgroup.id")
    
    studentgroup: StudentGroup = Relationship(
        sa_relationship_kwargs= {"lazy": "selection"}
    )
    
    amount: int = Field(default=0)

    start_time: datetime | None
    end_time: datetime | None

