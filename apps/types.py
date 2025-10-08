from enum import Enum, IntEnum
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


class Days(str, Enum):
    ALL_DAYS = "all_days"
    ODD_DAYS = "odd_days"
    EVEN_DAYS = "even_days"
    CUSTOM = "custom"


class WeekDays(IntEnum):
    MONDAY = 1
    TUESDAY = 2
    WEDNESDAY = 3
    THURSDAY = 4
    FRIDAY = 5
    SATURDAY = 6
    SUNDAY = 7


class GroupPaymentTypes(str, Enum):
    FREE = "free",
    ONE_TIME = "one_time",
    MONTHLY = "monthly",
    PER_LESSON = "per_lesson"


class AttendanceTypes(str, Enum):
    HERE = "here"
    NOT_HERE = "not_here"
    BONUS = "bonus"



class PaymentTypes(str, Enum):
    CASH = 'cash'
    TERMINAL = 'terminal'
    PAYME = 'payme'
    CLICK = 'click'


class PaymentStatus(str, Enum):
    APPROVED = 'approved'
    CANCELED = 'canceled'
    

# MyNumberType = Annotated[ Union[str, phonenumbers.PhoneNumber], PhoneNumberValidator() ]
# USNumberType = Annotated[ Union[str, phonenumbers.PhoneNumber], PhoneNumberValidator(supported_regions=['US'], default_region='US') ]

# class SomeModel(BaseModel):
#     phone_number: MyNumberType
#     us_number: USNumberType
