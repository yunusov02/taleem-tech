
import uuid

from sqlmodel import Field, Relationship
from src.db.basemodel import SoftDelete



class StudentLeftReason(SoftDelete, table=True):
    __tablename__ = "student_left_reasons"

    student_id: uuid.UUID = Field(foreign_key="student.id", primary_key=True)
    group_id: uuid.UUID = Field(foreign_key="group.id", primary_key=True)
    teacher_id: uuid.UUID = Field(foreign_key="user.id", primary_key=True)
    branch_id: uuid.UUID = Field(foreign_key="branch.id", primary_key=True)
    reason: str
    details: str | None = None


    student = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    group = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    teacher = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    branch = Relationship(sa_relationship_kwargs={"lazy": "selectin"})


    def __repr__(self) -> str:
        return f"<StudentLeftReason(student_id={self.student_id}, reason={self.reason})>"



