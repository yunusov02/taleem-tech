import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from src.core.types import PhoneNumberType, UserTypes


class UserBaseSchema(BaseModel):
    first_name: str = Field(min_length=2, max_length=50)
    last_name: str = Field(min_length=2, max_length=50)
    username: str = Field(min_length=2, max_length=50)
    email: EmailStr | None = None
    phone_number: PhoneNumberType
    centre_id: uuid.UUID
    title: UserTypes | None
    is_active: bool = True
    is_verified: bool = False
    is_superuser: bool = False


class UserCreateSchema(UserBaseSchema):
    password: str = Field(min_length=6, max_length=128)


class UserUpdateSchema(UserBaseSchema):
    pass


class UserReadSchema(UserBaseSchema):
    id: uuid.UUID
    created_at: datetime


class UserReadOnlySchema(BaseModel):
    id: uuid.UUID
    first_name: str = Field(min_length=2, max_length=50)
    last_name: str = Field(min_length=2, max_length=50)
    username: str = Field(min_length=2, max_length=50)
    phone_number: PhoneNumberType
    title: UserTypes | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UserPasswordChangeSchema(BaseModel):

    id: uuid.UUID
    old_password: str
    new_password: str
