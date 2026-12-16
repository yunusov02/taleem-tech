import uuid

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import or_
from sqlmodel import select

from apps import clock
from apps.auth.models import Membership
from apps.auth.schemas import MembershipSummary
from apps.auth.security import create_token, verify_password
from apps.auth.tenancy import membership_query
from apps.db.session import AsyncSessionLocal, SessionDependency
from apps.errors import forbidden, not_found
from apps.schemas import Reference
from apps.types import PhoneNumber
from apps.users.models import User

_phone = TypeAdapter(PhoneNumber)


async def authenticate(
    session: SessionDependency, login: str, password: str
) -> User | None:
    """Find a person by username or phone number. None: wrong credentials."""
    conditions = [User.username == login]
    try:
        conditions.append(User.phone_number == _phone.validate_python(login))
    except ValidationError:
        pass  # not a phone number

    statement = select(User).where(or_(*conditions), User.is_active)
    users = (await session.exec(statement)).all()
    # One person's username can look like another person's phone number.
    user = users[0] if len(users) == 1 else None
    if not await verify_password(password, user.password_hash if user else None):
        return None

    user.last_login_at = clock.now()
    return user


async def memberships(user_id: uuid.UUID) -> list[MembershipSummary]:
    """All centres of a person. Needs a session that is not bound to one centre."""
    async with AsyncSessionLocal() as session:
        rows = await session.exec(
            membership_query()
            .where(User.id == user_id)
            .order_by(Membership.created_at, Membership.id)
        )
        return [
            MembershipSummary(
                membership_id=membership.id,
                centre=Reference.model_validate(centre),
                roles=[Reference(id=r["id"], name=r["name"]) for r in roles or []],
            )
            for _, membership, centre, roles, _ in rows
        ]


async def issue_token(
    user_id: uuid.UUID,
    membership_id: uuid.UUID | None = None,
    role_id: uuid.UUID | None = None,
) -> str:
    """A token for one membership, the oldest one by default."""
    available = await memberships(user_id)
    if not available:
        raise forbidden("This account does not belong to any active centre")

    chosen = available[0]
    if membership_id is not None:
        chosen = next((m for m in available if m.membership_id == membership_id), None)
        if chosen is None:
            raise not_found("Membership")
    if role_id is not None and role_id not in {role.id for role in chosen.roles}:
        raise not_found("Role")

    return create_token(
        "api",
        {
            "sub": str(user_id),
            "membership": str(chosen.membership_id),
            "role": str(role_id) if role_id else None,
        },
    )
