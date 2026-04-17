import uuid
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
    model_validator,
)

from typing import Optional


class CentreBaseSchema(BaseModel):
    name: str
    phone: Optional[str] = None
    description: Optional[str] = None

    # @field_validator('name', mode="before")
    # @classmethod
    # def check_name(self, value):
    #     if value == "taleem":
    #         raise ValueError("The name of centre not should be taleem")
    #     return value

    # @computed_field
    # def full_name(self)-> str:
    #     return f"{self.name} {self.phone}"

    # @model_validator(mode='after')
    # def set_default_name(self):
    #     if self.name.strip() == '':
    #         self.name = f"User_{self.id}"
    #     return self

    model_config = ConfigDict(from_attributes=True)

    # Usage
    """
    test = CentreReadSchema.model_validate(orm_instance)
    """


class CentreCreateSchema(CentreBaseSchema):
    pass


class CentreUpdateSchema(CentreBaseSchema):
    pass


class CentreReadSchema(CentreBaseSchema):
    id: uuid.UUID



class CentreReadWithCEO(CentreReadSchema):
    centre_id: uuid.UUID
    centre_name: str
    centre_phone: Optional[str] = None
    centre_description: Optional[str] = None

    ceo_id: uuid.UUID
    ceo_first_name: str
    ceo_last_name: str
    ceo_email: Optional[str] = None
    ceo_phone_number: str

    