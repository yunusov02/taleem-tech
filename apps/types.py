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
    GRADUATED = "graduated"
    DROPPED_OUT = "dropped_out"


class StudentLeftReason(str, Enum):
    MOVED_TO_ANOTHER_CENTER = "moved_to_another_center"
    PERSONAL_REASONS = "personal_reasons"
    FINANCIAL_ISSUES = "financial_issues"
    LACK_OF_TIME = "lack_of_time"
    LOW_ATTENDANCE = "low_attendance"
    LOW_MOTIVATION = "low_motivation"
    HEALTH_ISSUES = "health_issues"
    DID_NOT_LIKE_TEACHER = "did_not_like_teacher"
    DID_NOT_LIKE_GROUP = "did_not_like_group"
    UNKNOWN = "unknown"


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

    @classmethod
    def from_int(cls, day_int: int) -> 'WeekDays | None':
        mapping = {
            0: WeekDays.MONDAY,
            1: WeekDays.TUESDAY,
            2: WeekDays.WEDNESDAY,
            3: WeekDays.THURSDAY,
            4: WeekDays.FRIDAY,
            5: WeekDays.SATURDAY,
            6: WeekDays.SUNDAY,
        }
        return mapping.get(day_int)


class GroupPaymentTypes(str, Enum):
    FREE = "free"
    MONTHLY = "monthly"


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
    ABSENT = "absent"
    LATE = "late"


class InvoiceTypes(str, Enum):
    INCOME = "income"
    OUTCOME = "outcome"


class ExpenseCategory(str, Enum):
    RENT = "rent"
    TAX = "tax"
    INTERNET = "internet"
    ELECTRICITY = "electricity"
    UTILITY = "utility"
    PHONE = "phone"
    INSURANCE = "insurance"
    MAINTENANCE = "maintenance"
    SECURITY = "security"
    CLEANING = "cleaning"
    AMORTIZATION = "amortization"
    SOFTWARE = "software"
    OTHER = "other"


class ExpenseFrequency(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"


class LeadStatus(str, Enum):
    NEW = "new"
    CONTACTED = "contacted"
    TRIAL_BOOKED = "trial_booked"
    TRIAL_ATTENDED = "trial_attended"
    CONVERTED = "converted"
    LOST = "lost"
    ON_HOLD = "on_hold"


    @classmethod
    def lead_included(cls) -> list['LeadStatus']:
        return [
            LeadStatus.NEW,
            LeadStatus.CONTACTED,
            LeadStatus.TRIAL_BOOKED,
            LeadStatus.TRIAL_ATTENDED,
            LeadStatus.CONVERTED,
        ]
    
    @classmethod
    def next_status(cls, old_status: 'LeadStatus') -> 'LeadStatus':
        current_index  = list(cls).index(old_status)
        if current_index + 1 < len(list(cls)):
            return list(cls)[current_index + 1]
        return old_status

class LeadSource(str, Enum):
    INSTAGRAM = "instagram"
    FACEBOOK = "facebook"
    WEBSITE = "website"
    REFERRAL = "referral"
    WALK_IN = "walk_in"
    PHONE_CALL = "phone_call"
    TELEGRAM = "telegram"
    EVENT = "event"


# MyNumberType = Annotated[ Union[str, phonenumbers.PhoneNumber], PhoneNumberValidator() ]
# USNumberType = Annotated[ Union[str, phonenumbers.PhoneNumber], PhoneNumberValidator(supported_regions=['US'], default_region='US') ]

# class SomeModel(BaseModel):
#     phone_number: MyNumberType
#     us_number: USNumberType
