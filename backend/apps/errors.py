"""Every error of the API in one shape.

    {"code": "group_full", "message": "The group is full", "details": {}, "fields": []}

`code` never changes: the interface translates it. `message` is for developers.
"""

from enum import Enum
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException


class ErrorCode(str, Enum):
    """The value, the HTTP status and the text. `{...}` is filled from the details.

    400: the request makes no sense. 409: it does, but not in the current state.
    """

    status: int
    message: str

    def __new__(cls, value: str, status: int, message: str) -> "ErrorCode":
        member = str.__new__(cls, value)
        member._value_ = value
        member.status, member.message = status, message
        return member

    # --- general ---
    BAD_REQUEST = "bad_request", 400, "Bad request"
    UNAUTHORIZED = "unauthorized", 401, "Could not validate credentials"
    WRONG_PASSWORD = "wrong_password", 401, "Incorrect username or password"
    WRONG_CODE = "wrong_code", 401, "The code is wrong or no longer works"
    TELEGRAM_OFF = "telegram_off", 409, "Codes are not sent here, use a password"
    PUSH_OFF = "push_off", 409, "This server sends no notifications"
    CSRF = "csrf", 403, "The CSRF token is missing or wrong"
    TOO_MANY_ATTEMPTS = "too_many_attempts", 429, "Too many attempts, try again later"
    WRONG_CURRENT_PASSWORD = (
        "wrong_current_password",
        400,
        "The current password is wrong",
    )
    FORBIDDEN = "forbidden", 403, "You are not allowed to do this"
    NOT_FOUND = "not_found", 404, "{resource} not found"
    METHOD_NOT_ALLOWED = "method_not_allowed", 405, "Method not allowed"
    INVALID_INPUT = "invalid_input", 422, "Some fields are not valid"
    INTERNAL_ERROR = "internal_error", 500, "Something went wrong"
    SESSION_STORE_DOWN = "session_store_down", 503, "Session store is unavailable"
    WRONG_DATES = "wrong_dates", 400, "The end is earlier than the beginning"

    # --- database rules ---
    ALREADY_EXISTS = "already_exists", 409, "Already exists ({rule})"
    BAD_REFERENCE = "bad_reference", 400, "Refers to a missing object ({rule})"
    VALUE_MISSING = "value_missing", 400, "A required value is missing ({rule})"
    OUT_OF_RANGE = "out_of_range", 400, "A value is out of range ({rule})"

    WRONG_PERIOD = "wrong_period", 400, "The days are in the wrong order or too far"

    # --- accounts, staff and roles ---
    NOT_OF_THIS_CENTRE = "not_of_this_centre", 403, "You do not work in this centre"
    NO_ACTIVE_CENTRE = "no_active_centre", 403, "No active centre for this account"
    DIRECTOR_PROTECTED = "director_protected", 403, "The director is managed elsewhere"
    ROLE_ABOVE_YOURS = "role_above_yours", 403, "You cannot manage the role {role}"
    PERMISSION_ABOVE_YOURS = (
        "permission_above_yours",
        403,
        "You cannot give a permission that you do not have",
    )
    ONLY_OWN_BRANCHES = (
        "only_own_branches",
        403,
        "You can only give access to your own branches",
    )
    OWN_JOB = "own_job", 403, "You cannot change or delete your own job"
    WORKS_ELSEWHERE = "works_elsewhere", 403, "This person works in another centre too"
    NO_BRANCH_CHOSEN = "no_branch_chosen", 400, "Choose a branch, or null for all"
    STILL_TEACHES = "still_teaches", 409, "The person still teaches a group"
    ROLE_BUILT_IN = "role_built_in", 409, "A built-in role cannot be deleted"
    ROLE_IN_USE = "role_in_use", 409, "Somebody still has this role"

    LEAVE_TAKEN = "leave_taken", 409, "There is another leave on these days"
    LEAVE_ANSWERED = "leave_answered", 409, "It has been answered already"
    OWN_LEAVE = "own_leave", 403, "Somebody else has to answer this"
    OWN_SUBSTITUTE = "own_substitute", 400, "Choose another person"
    NOTHING_TO_OBSERVE = (
        "nothing_to_observe",
        409,
        "The lesson has not begun or has no teacher",
    )
    OWN_LESSON = "own_lesson", 403, "You cannot judge your own lesson"
    NOT_YOUR_OBSERVATION = (
        "not_your_observation",
        403,
        "Only its author can change it",
    )

    # --- centre ---
    ROOM_IN_USE = "room_in_use", 409, "The room is still in the schedule of a group"
    BRANCH_IN_USE = "branch_in_use", 409, "The branch still has students or groups"
    COURSE_IN_USE = "course_in_use", 409, "The course still has {what}"
    COURSE_INSIDE_ITSELF = "course_inside_itself", 400, "A course is not its own part"
    FIELD_OPTIONS = "field_options", 400, "Options are for a select field only"
    FIELD_UNKNOWN = "field_unknown", 400, "Unknown custom fields: {keys}"
    FIELD_WRONG_VALUE = "field_wrong_value", 400, "Wrong value for the field {key}"
    FIELD_REQUIRED = "field_required", 400, "The custom field {key} is required"

    # --- students and groups ---
    STUDENT_IN_GROUP = "student_in_group", 409, "The student is still in a group"
    BALANCE_NOT_ZERO = "balance_not_zero", 409, "The student's balance is not zero"
    PARENT_NEEDED = (
        "parent_needed",
        409,
        "The student is a child: a parent has to agree",
    )
    GUARDIAN_ADDED = "guardian_added", 409, "This guardian has already been added"
    GROUP_CLOSED = "group_closed", 409, "The group is closed"
    GROUP_FULL = "group_full", 409, "The group is full"
    GROUP_NOT_EMPTY = "group_not_empty", 409, "The group has students or lessons"
    GROUP_CHARGED = "group_charged", 409, "Students have already been charged"
    ALREADY_IN_GROUP = "already_in_group", 409, "The student is already in this group"
    WAS_IN_GROUP = "was_in_group", 409, "The student was in this group until {day}"
    ALREADY_WAITING = "already_waiting", 409, "The student is already waiting for this"
    NOT_IN_GROUP = "not_in_group", 409, "The student is no longer in this group"
    MARKED_LATER = "marked_later", 409, "The student was marked after this day"
    ALREADY_FROZEN = "already_frozen", 409, "The place is already frozen on these days"
    NOT_FROZEN = "not_frozen", 409, "The place is not frozen"
    HAS_ATTENDED = "has_attended", 409, "The student has attended lessons"
    ROOM_IN_ANOTHER_BRANCH = (
        "room_in_another_branch",
        400,
        "The room is in another branch",
    )
    DAY_OR_WEEKDAY = "day_or_weekday", 400, "Send either `day` or `weekday`"
    IN_THE_PAST = "in_the_past", 400, "The day has already passed"
    IN_THE_FUTURE = "in_the_future", 400, "The day cannot be in the future"
    BEFORE_CURRENT_TEACHER = (
        "before_current_teacher",
        400,
        "The day is earlier than the start of the current teacher",
    )
    TIME_TAKEN = (
        "time_taken",
        409,
        "The {what} is busy on {when} {start}-{end}: {group}",
    )

    # --- lessons ---
    LESSON_CANCELLED = "lesson_cancelled", 409, "The lesson has been cancelled"
    LESSON_NOT_CANCELLED = (
        "lesson_not_cancelled",
        409,
        "The lesson has not been cancelled",
    )
    LESSON_MARKED = "lesson_marked", 409, "Attendance has been marked"
    LESSON_IN_SCHEDULE = (
        "lesson_in_schedule",
        409,
        "The lesson belongs to the schedule: cancel it instead",
    )
    LESSON_NOT_YET = "lesson_not_yet", 409, "The lesson has not taken place yet"
    TOPIC_OF_ANOTHER_COURSE = (
        "topic_of_another_course",
        400,
        "The topic belongs to another course",
    )
    NO_HOMEWORK = "no_homework", 409, "There is no homework to check at this lesson"
    WRONG_SCORE = "wrong_score", 400, "The scores do not fit this exam"
    NOT_ON_THE_ROSTER = (
        "not_on_the_roster",
        400,
        "Not in the group on that day: {students}",
    )

    # --- money ---
    REFUND_TOO_LARGE = "refund_too_large", 409, "The refund is more than the balance"
    INSTALMENTS_TOO_LARGE = (
        "instalments_too_large",
        409,
        "The parts together are more than the debt",
    )
    PREPAYMENT_TOO_SMALL = (
        "prepayment_too_small",
        409,
        "For this discount {amount} has to be paid",
    )
    SIBLING_RULE_EXISTS = (
        "sibling_rule_exists",
        409,
        "There is already a discount for brothers and sisters",
    )
    PROMO_CODE_TAKEN = "promo_code_taken", 409, "There is already such a promo code"
    PROMO_UNKNOWN = "promo_unknown", 404, "There is no such promo code"
    PROMO_OVER = "promo_over", 409, "The promo code no longer works"
    PROMO_USED = "promo_used", 409, "The student already has a promo code"
    PAYMENT_CANCELLED = "payment_cancelled", 409, "The payment is already cancelled"
    PAYMENT_ONLINE = (
        "payment_online",
        409,
        "This payment is recorded and cancelled by the payment system itself",
    )
    PROVIDER_INCOMPLETE = (
        "provider_incomplete",
        400,
        "Fill in everything that this payment system needs",
    )
    REGISTRY_UNKNOWN = (
        "registry_unknown",
        400,
        "No payment of this payment system was found in the file",
    )
    PAYMENT_TOO_OLD = "payment_too_old", 409, "Only today's payments can be cancelled"
    ENTRY_REVERSED = "entry_reversed", 409, "The entry has already been reversed"
    ENTRY_AUTOMATIC = "entry_automatic", 409, "This entry belongs to a document"
    SHIFT_OPEN = "shift_open", 409, "Your cash shift here is already open"
    SHIFT_REQUIRED = "shift_required", 409, "Open a cash shift first"
    SHIFT_CLOSED = "shift_closed", 409, "The cash shift has already been closed"
    ADVANCE_GIVEN = (
        "advance_given",
        409,
        "An advance was given. Cancel it first",
    )
    RULE_USED = "rule_used", 409, "Somebody was paid by this rule. End it instead"
    NOTHING_TO_PAY = "nothing_to_pay", 409, "Nothing is left to pay"
    PAYROLL_STATUS = "payroll_status", 409, "The payroll is already {status}"

    # --- leads ---
    LOST_REASON_REQUIRED = "lost_reason_required", 400, "Say why the lead is lost"
    STAGE_IN_USE = "stage_in_use", 409, "There are leads in the stage {name}"
    STAGES_INCOMPLETE = (
        "stages_incomplete",
        400,
        "The first stage must be open; a stage of success and of loss are needed",
    )
    APPLICATIONS_CLOSED = "applications_closed", 503, "Applications are not accepted"
    LINK_CLOSED = "link_closed", 404, "This link does not work any more"
    LEAD_EXISTS = (
        "lead_exists",
        409,
        "There is already an open lead with this phone number",
    )
    LEAD_IS_STUDENT = "lead_is_student", 409, "The lead is already a student"
    TRIAL_FOLLOWS_LESSON = (
        "trial_follows_lesson",
        409,
        "The time of a trial is the time of its lesson: choose another lesson",
    )

    # --- Telegram and messages ---
    TELEGRAM_LAUNCH = "telegram_launch", 400, "Open the page from Telegram again"
    CARD_UNKNOWN = "card_unknown", 404, "There is no student with this code"
    COINS_OFF = "coins_off", 409, "This centre gives no coins"
    COINS_NOT_ENOUGH = "coins_not_enough", 409, "There are not enough coins"
    SITE_ADDRESS_TAKEN = (
        "site_address_taken",
        409,
        "Another centre already has this address",
    )
    TOO_MANY_PICTURES = "too_many_pictures", 409, "The site has too many pictures"
    PHONE_LINE_OFF = "phone_line_off", 409, "The centre has no telephone line here"
    PHONE_LINE_REFUSED = (
        "phone_line_refused",
        409,
        "The telephone service has refused: check the address and the key",
    )
    PHONE_LINE_SILENT = "phone_line_silent", 502, "The telephone service is silent"
    NO_EXTENSION = "no_extension", 409, "You have no telephone of your own here"
    CALLS_FROM_BROWSER = (
        "calls_from_browser",
        409,
        "With this line calls are made in the browser",
    )
    NO_RECORDING = "no_recording", 404, "There is no recording of this call"
    ASSISTANT_OFF = "assistant_off", 409, "The centre has not switched the assistant on"
    CHAT_OFF = "chat_off", 409, "This server has no key for the AI: there is no chat"
    CHAT_BUSY = "chat_busy", 503, "The AI is busy or cannot be reached, try again"
    CHAT_FAILED = "chat_failed", 502, "The AI could not answer"
    QUESTIONS_OVER = (
        "questions_over",
        409,
        "The centre has asked its {limit} questions of this month",
    )
    PROGRAM_UNKNOWN = (
        "program_unknown",
        400,
        "Nothing can be learnt about this program: {reason}",
    )
    KEY_UNKNOWN = "key_unknown", 401, "The key is wrong or does not work any more"
    KEY_NOT_ALLOWED = "key_not_allowed", 403, "This key has no permission {permission}"
    TOO_MANY_PROGRAMS = "too_many_programs", 409, "There are {limit} of them already"
    CHAT_NEEDS_PEOPLE = "chat_needs_people", 400, "Choose somebody to write to"
    CHAT_NEEDS_NAME = "chat_needs_name", 400, "A group needs a name"
    CHAT_OF_TWO = "chat_of_two", 409, "This is a chat of two people, not a group"
    CHAT_IS_FULL = "chat_is_full", 409, "A group has at most {limit} people"
    CHAT_CLOSED = "chat_closed", 409, "This person does not work here any more"
    MESSAGE_TOO_OLD = "message_too_old", 409, "It can be changed for an hour only"
    PROGRAM_WRONG = "program_wrong", 400, "The program asks in a wrong way: {reason}"
    PRIZE_IS_OVER = "prize_is_over", 409, "This prize is out of stock"
    ORDER_CLOSED = "order_closed", 409, "The order is already closed"
    REFERRAL_SELF = "referral_self", 409, "A student cannot bring themselves"
    REFERRAL_PAID = (
        "referral_paid",
        409,
        "The bonus has already been given for this student",
    )
    MESSAGE_UNKNOWN_WORDS = (
        "message_unknown_words",
        400,
        "These words cannot be filled in: {words}",
    )

    # --- Excel files ---
    FILE_UNREADABLE = "file_unreadable", 400, "Not an Excel file (.xlsx)"
    FILE_TOO_LARGE = "file_too_large", 400, "The file is too large"
    NOT_A_PICTURE = "not_a_picture", 400, "Not a PNG, JPEG or WebP picture"
    FILE_EMPTY = "file_empty", 400, "The file has no rows"
    TOO_MANY_ROWS = "too_many_rows", 400, "More than {limit} rows"
    COLUMNS_MISSING = "columns_missing", 400, "Columns are missing: {columns}"
    NOT_IN_LIST = "not_in_list", 400, "There is no {value}"
    SEVERAL_MATCH = "several_match", 409, "More than one is called {value}"
    ROW_REPEATED = "row_repeated", 409, "The same as row {row}"
    PRICE_FOR_ONE_GROUP = (
        "price_for_one_group",
        400,
        "An agreed price belongs to one group, but there are several",
    )
    ROW_LOADED = "row_loaded", 409, "This has already been loaded"


class FieldError(BaseModel):
    field: str  # "guardians.0.phone_number"
    code: str
    message: str


class ErrorBody(BaseModel):
    """What every answer that is not 2xx looks like."""

    code: ErrorCode
    message: str
    details: dict[str, Any] = {}
    fields: list[FieldError] = []


class ApiError(HTTPException):
    def __init__(
        self, code: ErrorCode, *, headers: dict[str, str] | None = None, **details: Any
    ):
        self.code = code
        self.details = details
        message = code.message.format(**details) if details else code.message
        super().__init__(code.status, message, headers)


def not_found(resource: str) -> ApiError:
    return ApiError(ErrorCode.NOT_FOUND, resource=resource)


# PostgreSQL error codes: https://www.postgresql.org/docs/current/errcodes-appendix.html
_DATABASE_RULES = {
    "23505": ErrorCode.ALREADY_EXISTS,
    "23503": ErrorCode.BAD_REFERENCE,
    "23502": ErrorCode.VALUE_MISSING,
    "23514": ErrorCode.OUT_OF_RANGE,
}


def integrity_error(error: IntegrityError) -> ApiError:
    """Say what is wrong instead of calling every failure a unique violation."""
    cause = getattr(error.orig, "__cause__", None)
    code = _DATABASE_RULES.get(
        getattr(error.orig, "sqlstate", None), ErrorCode.BAD_REQUEST
    )
    rule = getattr(cause, "constraint_name", None) or getattr(cause, "column_name", "")
    return ApiError(code, rule=rule)


# --- handlers -------------------------------------------------------------

_BY_STATUS = {
    401: ErrorCode.UNAUTHORIZED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
}


def _answer(status: int, body: ErrorBody, headers: Any = None) -> JSONResponse:
    return JSONResponse(jsonable_encoder(body), status, headers)


async def _http_error(request: Request, error: StarletteHTTPException) -> JSONResponse:
    """Also errors of the framework itself, such as an unknown address."""
    body = ErrorBody(
        code=getattr(error, "code", None)
        or _BY_STATUS.get(error.status_code, ErrorCode.BAD_REQUEST),
        message=str(error.detail),
        details=getattr(error, "details", {}),
    )
    return _answer(error.status_code, body, error.headers)


async def _invalid_input(
    request: Request, error: RequestValidationError
) -> JSONResponse:
    fields = [
        FieldError(
            # The first part only says "body", "query" or "path".
            field=".".join(str(part) for part in e["loc"][1:]),
            code=e["type"],
            message=e["msg"].removeprefix("Value error, "),
        )
        for e in error.errors()
    ]
    code = ErrorCode.INVALID_INPUT
    return _answer(
        code.status, ErrorBody(code=code, message=code.message, fields=fields)
    )


async def _broken_rule(request: Request, error: IntegrityError) -> JSONResponse:
    """A database rule that was broken before `save` could explain it."""
    return await _http_error(request, integrity_error(error))


async def _unexpected(request: Request, error: Exception) -> JSONResponse:
    """The server still writes the traceback to its log."""
    code = ErrorCode.INTERNAL_ERROR
    return _answer(code.status, ErrorBody(code=code, message=code.message))


def register_errors(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _invalid_input)
    app.add_exception_handler(IntegrityError, _broken_rule)
    app.add_exception_handler(Exception, _unexpected)
