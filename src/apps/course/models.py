import uuid

from sqlmodel import Field, Relationship, SQLModel

from src.apps.centre.models import Centre
from src.db.basemodel import SoftDelete


class Course(SoftDelete, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(nullable=False, min_length=1, max_length=50)

    parent_id: uuid.UUID | None = Field(default=None, foreign_key="course.id")

    centre_id: uuid.UUID = Field(foreign_key="centre.id")
    centre: Centre = Relationship(sa_relationship_kwargs={"lazy": "selectin"})

    def __repr__(self):
        return f"<Course: {self.name}>"


class Curriculum(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    name: str
    description: str

    course_id: uuid.UUID = Field(foreign_key="course.id")
    course: Course = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
