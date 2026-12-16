import uuid

from pydantic import BaseModel, Field

from apps.schemas import Input, NewPassword, Output, Password, Reference


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginInput(Input):
    login: str = Field(min_length=1, max_length=100)  # username or phone number
    password: Password


class PasswordInput(Input):
    current: Password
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


class Me(BaseModel):
    user: CurrentUser
    membership_id: uuid.UUID
    centre: Reference
    roles: list[Reference]
    permissions: list[str]
    branch_ids: list[uuid.UUID] | None  # empty value: every branch
    own_groups_only: bool
    memberships: list[MembershipSummary]
    # Goes into the X-CSRF-Token header of every request that changes something.
    csrf_token: str
