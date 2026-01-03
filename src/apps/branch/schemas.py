import uuid
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from src.apps.centre.schemas import CentreReadSchema
from src.apps.users.schemas import UserReadOnlySchema


class BranchBaseSchema(BaseModel):
    name: str = Field(min_length=2, max_length=30)
    location: Optional[str] = None


class BranchCreateSchema(BranchBaseSchema):
    centre_id: uuid.UUID
    manager_id: uuid.UUID


class BranchUpdateSchema(BranchBaseSchema):
    manager_id: uuid.UUID


class BranchReadSchema(BranchBaseSchema):
    id: uuid.UUID

    centre: CentreReadSchema
    manager: UserReadOnlySchema

    model_config = ConfigDict(from_attributes=True)


class BranchOnlyReadSchema(BranchBaseSchema):
    id: uuid.UUID

    model_config = ConfigDict(from_attributes=True)
