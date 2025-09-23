from enum import Enum
from typing import Annotated, Union
from dataclasses import dataclass
import phonenumbers
from pydantic import BeforeValidator
from apps.validator import uz_phone_validator


PhoneNumberType = Annotated[str, BeforeValidator(uz_phone_validator)]

class GenderType(str, Enum):
    FEMALE = "female"
    MALE = "male"


class StudentType(str, Enum):
    ACTIVE = "active"
    FREEZE = "freeze"
    SUSPENDED = "suspended"
    GRADUATED = "graduated"
    DROPPED_OUT = "dropped_out"


class UserTypes(str, Enum):
    TEACHER = "teacher"
    ADMIN = "admin"
    MANAGER = "manager"
    HR = "hr"
    FINANCE = "finance"
    MARKETING = "marketing"
    TECH_STAFF = "tech_staff"
    CEO = "ceo"




# MyNumberType = Annotated[ Union[str, phonenumbers.PhoneNumber], PhoneNumberValidator() ] 
# USNumberType = Annotated[ Union[str, phonenumbers.PhoneNumber], PhoneNumberValidator(supported_regions=['US'], default_region='US') ]

# class SomeModel(BaseModel): 
#     phone_number: MyNumberType 
#     us_number: USNumberType

