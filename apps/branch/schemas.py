import uuid

from pydantic import Field

from apps.schemas import Input, Output, partial


class BranchInput(Input):
    name: str = Field(min_length=2, max_length=50)
    location: str | None = None
    manager_id: uuid.UUID | None = None  # staff


BranchUpdate = partial("BranchUpdate", BranchInput)


class BranchRead(Output):
    id: uuid.UUID
    name: str
    location: str | None
    manager_id: uuid.UUID | None
