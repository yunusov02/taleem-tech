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


class WeekDays(str, Enum):
    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"
    SUNDAY = "sunday"

    @property
    def number(self) -> int:
        mapping = {
            WeekDays.MONDAY: 1,
            WeekDays.TUESDAY: 2,
            WeekDays.WEDNESDAY: 3,
            WeekDays.THURSDAY: 4,
            WeekDays.FRIDAY: 5,
            WeekDays.SATURDAY: 6,
            WeekDays.SUNDAY: 7,
        }
        return mapping[self]


    # @property
    # def number(self) -> int:
    #     return list(WeekDays).index(self) + 1


class GroupPaymentTypes(str, Enum):
    FREE = ("free",)
    ONE_TIME = ("one_time",)
    MONTHLY = ("monthly",)
    PER_LESSON = "per_lesson"


class AttendanceTypes(str, Enum):
    HERE = "here"
    NOT_HERE = "not_here"
    BONUS = "bonus"


class PaymentTypes(str, Enum):
    CASH = "cash"
    TERMINAL = "terminal"
    PAYME = "payme"
    CLICK = "click"


class PaymentStatus(str, Enum):
    APPROVED = "approved"
    CANCELED = "canceled"


class SalaryTypes(str, Enum):
    FIXED = "fixed"
    PERCENTAGE = "percentage"


class AttendanceType(str, Enum):
    HERE = "here"
    NOT_HERE = "not_here"
    LATE = "late"


class InvoiceTypes(str, Enum):
    INCOME = "income"
    OUTCOME = "outcome"


class InvoiceCategory(str, Enum):
    STUDENT = "student"
    TAX = "tax"
    UTILITY = "utility"
    SALARY = "salary"
    RENT = "rent"
    BOOKS = "books"
    EXAM = "exam"
    CONSULTING = "consulting"
    EVENT = "event"
    MARKETING = "marketing"
    SOFTWARE = "software"
    TRAINING = "training"
    AMORTIZATION = "amortization"
    BONUS = "bonus"
    REINVEST = "reinvest"
    OTHER = "other"


class LeadStatus(str, Enum):
    NEW = "new"
    CONTACTED = "contacted"
    TRIAL_BOOKED = "trial_booked"
    TRIAL_ATTENDED = "trial_attended"
    CONVERTED = "converted"
    LOST = "lost"
    ON_HOLD = "on_hold"


class LeadSource(str, Enum):
    INSTAGRAM = "instagram"
    FACEBOOK = "facebook"
    WEBSITE = "website"
    REFERRAL = "referral"
    WALK_IN = "walk_in"
    PHONE_CALL = "phone_call"
    TELEGRAM = "telegram"
    EVENT = "event"
    EMAIL_SMS = "email_sms"
    GOOGLE = "google"


# MyNumberType = Annotated[ Union[str, phonenumbers.PhoneNumber], PhoneNumberValidator() ]
# USNumberType = Annotated[ Union[str, phonenumbers.PhoneNumber], PhoneNumberValidator(supported_regions=['US'], default_region='US') ]

# class SomeModel(BaseModel):
#     phone_number: MyNumberType
#     us_number: USNumberType
