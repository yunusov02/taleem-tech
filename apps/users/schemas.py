import uuid
from pydantic import BaseModel, Field, EmailStr
from apps.types import PhoneNumberType, UserTypes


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
