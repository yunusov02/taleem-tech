from enum import Enum
from typing import Annotated

from pydantic import AfterValidator

from apps.validator import phone_validator

PhoneNumber = Annotated[str, AfterValidator(phone_validator)]


class RoleCode(str, Enum):
    """Roles every centre starts with. A centre may add its own (code is empty)."""

    CEO = "ceo"
    MANAGER = "manager"
    ADMIN = "admin"
    TEACHER = "teacher"
    FINANCE = "finance"
    HR = "hr"
    MARKETING = "marketing"
    TECH_STAFF = "tech_staff"


class Gender(str, Enum):
    FEMALE = "female"
    MALE = "male"


class Weekday(str, Enum):
    """Declared in the order of `date.weekday()`."""

    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"
    SUNDAY = "sunday"


# --- students and groups --------------------------------------------------


class StudentStatus(str, Enum):
    ACTIVE = "active"
    FROZEN = "frozen"
    GRADUATED = "graduated"
    LEFT = "left"


class GuardianRelation(str, Enum):
    MOTHER = "mother"
    FATHER = "father"
    OTHER = "other"


class GroupStatus(str, Enum):
    FORMING = "forming"
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class EnrollmentStatus(str, Enum):
    ACTIVE = "active"
    FROZEN = "frozen"
    COMPLETED = "completed"
    TRANSFERRED = "transferred"  # to another group: the centre has not lost them
    LEFT = "left"


class LeftReason(str, Enum):
    MOVED_TO_ANOTHER_CENTER = "moved_to_another_center"
    PERSONAL_REASONS = "personal_reasons"
    FINANCIAL_ISSUES = "financial_issues"
    LACK_OF_TIME = "lack_of_time"
    LOW_ATTENDANCE = "low_attendance"
    LOW_MOTIVATION = "low_motivation"
    HEALTH_ISSUES = "health_issues"
    DID_NOT_LIKE_TEACHER = "did_not_like_teacher"
    DID_NOT_LIKE_GROUP = "did_not_like_group"
    GROUP_CLOSED = "group_closed"
    UNKNOWN = "unknown"


class WaitlistStatus(str, Enum):
    WAITING = "waiting"
    ENROLLED = "enrolled"
    CANCELLED = "cancelled"


class LessonStatus(str, Enum):
    PLANNED = "planned"
    HELD = "held"
    CANCELLED = "cancelled"


class AttendanceStatus(str, Enum):
    """Used for students and for staff."""

    PRESENT = "present"
    LATE = "late"
    ABSENT = "absent"
    EXCUSED = "excused"


class HomeworkStatus(str, Enum):
    DONE = "done"
    PARTLY = "partly"
    MISSED = "missed"


# --- people who work here -------------------------------------------------


class CandidateStage(str, Enum):
    NEW = "new"
    INTERVIEW = "interview"
    TRIAL = "trial"  # they give a lesson while somebody watches
    HIRED = "hired"
    REJECTED = "rejected"


class LeaveKind(str, Enum):
    VACATION = "vacation"
    SICK = "sick"
    UNPAID = "unpaid"
    OTHER = "other"


class LeaveStatus(str, Enum):
    ASKED = "asked"
    APPROVED = "approved"
    DECLINED = "declined"


class KpiMetric(str, Enum):
    """What is counted for a month: apps/work/kpi.py. All but the first two in percent."""

    LESSONS = "lessons"
    OBSERVATION = "observation"  # 1–5
    PROMPT = "prompt"  # lessons that were marked on the same day
    ATTENDANCE = "attendance"
    KEPT = "kept"  # students who have not left
    HOMEWORK = "homework"  # lessons that gave some
    EXAMS = "exams"
    LEADS_WON = "leads_won"
    TASKS_DONE = "tasks_done"  # not later than they were planned


class SiteBlockKind(str, Enum):
    """The parts of the public page of a centre. This is also their first order."""

    COURSES = "courses"
    ABOUT = "about"
    NUMBERS = "numbers"
    TEACHERS = "teachers"
    RESULTS = "results"
    REVIEWS = "reviews"
    GALLERY = "gallery"
    QUESTIONS = "questions"
    BRANCHES = "branches"
    FORM = "form"


class DomainState(str, Enum):
    WAITING_DNS = "waiting_dns"  # the centre has to write two records
    WAITING_CERTIFICATE = "waiting_certificate"  # our server has to get one
    LIVE = "live"


class DomainProblem(str, Enum):
    NO_PROOF = "no_proof"
    NO_ADDRESS = "no_address"
    WRONG_ADDRESS = "wrong_address"
    TAKEN = "taken"  # another centre still proves that it is theirs
    SILENT = "silent"  # the servers of the name do not answer
    CERTIFICATE = "certificate"


class SiteColour(str, Enum):
    BLUE = "blue"
    GREEN = "green"
    VIOLET = "violet"
    ORANGE = "orange"
    RED = "red"
    INK = "ink"


class AgreedAs(str, Enum):
    """Who has agreed that the home of a student is on the map."""

    STUDENT = "student"
    GUARDIAN = "guardian"


class RiskReason(str, Enum):
    """Why a student may leave: apps/analytics/risk.py."""

    MISSED_ROW = "missed_row"
    MISSED_TWO = "missed_two"
    LOW_ATTENDANCE = "low_attendance"
    ATTENDANCE_FELL = "attendance_fell"
    DEBT = "debt"
    LOW_GRADES = "low_grades"
    NO_HOMEWORK = "no_homework"
    FROZEN_LONG = "frozen_long"


class ComparedBy(str, Enum):
    """What centres are compared by: apps/analytics/compare.py."""

    ATTENDANCE = "attendance"
    COLLECTED = "collected"
    LEFT = "left"
    FILLED = "filled"
    LEADS = "leads"
    PER_STUDENT = "per_student"


class WebhookEvent(str, Enum):
    """What other programs of a centre are told: apps/open/events.py."""

    STUDENT_CREATED = "student.created"
    STUDENT_UPDATED = "student.updated"
    ENROLLMENT_CREATED = "enrollment.created"
    ENROLLMENT_ENDED = "enrollment.ended"
    PAYMENT_CREATED = "payment.created"  # a refund as well
    PAYMENT_CANCELLED = "payment.cancelled"
    LEAD_CREATED = "lead.created"
    LEAD_UPDATED = "lead.updated"
    LESSON_HELD = "lesson.held"
    PING = "ping"  # a test


class DeliveryState(str, Enum):
    WAITING = "waiting"
    DELIVERED = "delivered"
    FAILED = "failed"


class ListKind(str, Enum):
    """A list that can be taken away as an Excel file: apps/analytics/lists.py."""

    STUDENTS = "students"
    DEBTORS = "debtors"
    PAYMENTS = "payments"
    ATTENDANCE = "attendance"
    LEADS = "leads"
    CASH = "cash"
    GROUPS = "groups"


# --- exams ----------------------------------------------------------------


class ExamKind(str, Enum):
    """How an exam is counted: apps/study/scores.py."""

    POINTS = "points"  # an own one, out of any number
    IELTS = "ielts"
    CEFR = "cefr"
    DTM = "dtm"


# --- money ----------------------------------------------------------------


class PriceType(str, Enum):
    FREE = "free"
    MONTHLY = "monthly"
    COURSE = "course"
    LESSON = "lesson"


class DiscountKind(str, Enum):
    PERCENT = "percent"
    AMOUNT = "amount"  # taken off the price once per month, course or lesson


class DiscountReason(str, Enum):
    """Why a rule gives a discount."""

    SIBLING = "sibling"
    PREPAYMENT = "prepayment"
    PROMO = "promo"


class FreezeReason(str, Enum):
    ASKED = "asked"  # a journey, an illness
    DEBT = "debt"  # by itself, until the debt is paid


class PaymentKind(str, Enum):
    PAYMENT = "payment"
    REFUND = "refund"


class PaymentMethod(str, Enum):
    CASH = "cash"
    TERMINAL = "terminal"
    TRANSFER = "transfer"
    PAYME = "payme"
    CLICK = "click"
    UZUM = "uzum"


class OnlineProvider(str, Enum):
    """Those that tell us about a payment themselves. The same names as above."""

    PAYME = "payme"
    CLICK = "click"
    UZUM = "uzum"


class OnlineState(str, Enum):
    CREATED = "created"  # the money has not been taken from the card yet
    PAID = "paid"
    CANCELLED = "cancelled"  # it was never taken
    REFUNDED = "refunded"  # it was given back later


class PaymentStatus(str, Enum):
    APPROVED = "approved"
    CANCELLED = "cancelled"


class InstalmentState(str, Enum):
    """A debt that is paid in parts. It is never stored: payments say it."""

    KEPT = "kept"
    LATE = "late"


class LedgerKind(str, Enum):
    """Why a student's balance changed."""

    CHARGE = "charge"
    DISCOUNT = "discount"
    PAYMENT = "payment"
    REFUND = "refund"
    BONUS = "bonus"
    ADJUSTMENT = "adjustment"


class CoinKind(str, Enum):
    """Why a student has more or fewer coins."""

    LESSON = "lesson"
    GIFT = "gift"  # by hand, also when coins are taken back
    PRIZE = "prize"


class OrderStatus(str, Enum):
    NEW = "new"
    GIVEN = "given"
    CANCELLED = "cancelled"


class CashCategory(str, Enum):
    """Why the centre's own money changed.

    The first two are written by payments and payrolls, the rest by hand.
    """

    STUDENT_PAYMENT = "student_payment"
    SALARY = "salary"
    OTHER_INCOME = "other_income"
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
    MARKETING = "marketing"
    OTHER_EXPENSE = "other_expense"
    # Money that only changes hands: neither income nor expense.
    TRANSFER = "transfer"  # e.g. from the cash box to the bank
    OWNER_IN = "owner_in"
    OWNER_OUT = "owner_out"


class ExpenseFrequency(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"


class SalaryKind(str, Enum):
    FIXED = "fixed"
    PERCENT = "percent"  # of what the lessons cost the students
    PERCENT_PAID = "percent_paid"  # of that, only what they have paid for
    PER_LESSON = "per_lesson"
    PER_HOUR = "per_hour"
    PER_STUDENT = "per_student"  # for a month of one student
    PER_VISIT = "per_visit"  # for everybody who came, every time


class PayrollStatus(str, Enum):
    DRAFT = "draft"
    APPROVED = "approved"
    PAID = "paid"


class PayrollLineKind(str, Enum):
    BASE = "base"
    BONUS = "bonus"
    PENALTY = "penalty"
    ADVANCE = "advance"  # already given, so it is taken off
    CORRECTION = "correction"  # an earlier month turned out otherwise


# --- marketing ------------------------------------------------------------


class LeadSource(str, Enum):
    INSTAGRAM = "instagram"
    FACEBOOK = "facebook"
    WEBSITE = "website"
    REFERRAL = "referral"
    WALK_IN = "walk_in"
    PHONE_CALL = "phone_call"
    TELEGRAM = "telegram"
    EVENT = "event"


class LeadStageKind(str, Enum):
    OPEN = "open"
    WON = "won"
    LOST = "lost"


class LostReason(str, Enum):
    PRICE = "price"
    SCHEDULE = "schedule"
    LOCATION = "location"
    NO_ANSWER = "no_answer"
    COMPETITOR = "competitor"
    NOT_READY = "not_ready"
    INVALID_CONTACT = "invalid_contact"
    OTHER = "other"


class LeadTaskKind(str, Enum):
    CALL = "call"
    MESSAGE = "message"
    MEETING = "meeting"
    TRIAL = "trial"


# --- messages -------------------------------------------------------------


class MessageKind(str, Enum):
    """Why a message is sent. Nobody writes them by hand."""

    DEBT = "debt"
    INSTALMENT = "instalment"  # a part of the debt has to be paid tomorrow
    INSTALMENT_LATE = "instalment_late"
    FROZEN = "frozen"
    ARRIVED = "arrived"
    ABSENCE = "absence"
    LESSON_MOVED = "lesson_moved"
    LESSON_CANCELLED = "lesson_cancelled"
    TRIAL = "trial"
    # To those who work in the centre:
    UNMARKED = "unmarked"
    NEW_LEAD = "new_lead"
    MISSED_CALL = "missed_call"
    NEW_CANDIDATE = "new_candidate"
    DOCUMENT_ENDS = "document_ends"
    LEAVE_ASKED = "leave_asked"
    LEAVE_ANSWERED = "leave_answered"
    CHAT = "chat"  # a colleague has written and it is not read yet
    DAILY_REPORT = "daily_report"


class MessageChannel(str, Enum):
    TELEGRAM = "telegram"
    PUSH = "push"
    SMS = "sms"


class MessageStatus(str, Enum):
    PENDING = "pending"
    SENT = "sent"
    UNREACHABLE = "unreachable"  # not in Telegram, and SMS is off
    EXPIRED = "expired"  # it was too late to send it
    FAILED = "failed"


# --- telephone ------------------------------------------------------------


class PhoneService(str, Enum):
    ONLINEPBX = "onlinepbx"
    OWN = "own"  # a number of any operator, with our exchange: apps/calls/exchange.py


class CallDirection(str, Enum):
    IN = "in"  # they are calling us
    OUT = "out"


class CallState(str, Enum):
    RINGING = "ringing"
    TALKING = "talking"
    DONE = "done"
    MISSED = "missed"  # nobody has answered: we did not, or they did not


class CallerKind(str, Enum):
    STUDENT = "student"
    GUARDIAN = "guardian"
    LEAD = "lead"
    STAFF = "staff"


class AssistantSource(str, Enum):
    CHAT = "chat"  # the page of the assistant in Tizm
    MCP = "mcp"  # another program that somebody has connected


# --- settings -------------------------------------------------------------


class CustomFieldEntity(str, Enum):
    STUDENT = "student"
    LEAD = "lead"


class CustomFieldType(str, Enum):
    TEXT = "text"
    NUMBER = "number"
    DATE = "date"
    BOOLEAN = "boolean"
    SELECT = "select"


class AuditAction(str, Enum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
