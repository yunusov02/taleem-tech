import uuid

from pydantic import BaseModel, Field

from apps.schemas import Input, NewPassword, Output, Password, Reference
from apps.types import PhoneNumber, SiteColour


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginInput(Input):
    login: str = Field(min_length=1, max_length=100)  # username or phone number
    password: Password


class LoginWays(Output):
    telegram_bot: str | None  # its name. Empty: there are only passwords


class CodeInput(Input):
    phone_number: PhoneNumber


class CodeLoginInput(CodeInput):
    code: str = Field(pattern=r"^\d{6}$")


class PasswordInput(Input):
    # Not asked right after logging in with a code: that is how it is replaced.
    current: Password | None = None
    new: NewPassword


class SwitchInput(Input):
    membership_id: uuid.UUID
    # Work in one role only. Empty: all roles together.
    role_id: uuid.UUID | None = None


class CurrentUser(Output):
    id: uuid.UUID
    first_name: str
    last_name: str
    phone_number: str
    username: str | None


class MembershipSummary(BaseModel):
    """One of the centres the person can switch to."""

    membership_id: uuid.UUID
    centre: Reference
    roles: list[Reference]


class CurrentCentre(Reference):
    logo_url: str | None  # empty: ours stands in the menu
    colour: SiteColour
    uses_coins: bool
    has_phone_line: bool  # calls come here
    uses_assistant: bool  # an AI may read the data of the centre


class Me(BaseModel):
    user: CurrentUser
    membership_id: uuid.UUID
    centre: CurrentCentre
    roles: list[Reference]
    permissions: list[str]
    branch_ids: list[uuid.UUID] | None  # empty value: every branch
    own_groups_only: bool
    extension: str | None  # of the telephone on their desk
    memberships: list[MembershipSummary]
    # Goes into the X-CSRF-Token header of every request that changes something.
    csrf_token: str
    # Right after logging in with a code, or when there is no password yet.
    can_set_password: bool
    has_password: bool
