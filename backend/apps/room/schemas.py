import uuid

from pydantic import Field

from apps.schemas import Input, Output, Reference, partial


class RoomInput(Input):
    branch_id: uuid.UUID
    name: str = Field(min_length=1, max_length=50)
    capacity: int | None = Field(default=None, gt=0)


RoomUpdate = partial("RoomUpdate", RoomInput, exclude={"branch_id"})


class RoomRead(Output):
    id: uuid.UUID
    name: str
    capacity: int | None
    branch: Reference
