import uuid
from datetime import timedelta

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import or_
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.codes import use_code
from apps.auth.models import Membership
from apps.auth.schemas import MembershipSummary, PasswordInput
from apps.auth.security import (
    create_token,
    decode_token,
    password_version,
    set_password,
    verify_password,
)
from apps.auth.tenancy import Tenant, membership_query
from apps.centre.models import Centre
from apps.crud import save
from apps.db.redis import RedisError, attempts, count_attempt
from apps.db.session import AsyncSessionLocal
from apps.errors import ApiError, ErrorCode, not_found
from apps.schemas import Reference
from apps.types import PhoneNumber
from apps.users.models import User

_phone = TypeAdapter(PhoneNumber)


async def log_in(
    session: AsyncSession, address: str, login: str, password: str
) -> User:
    """Guessing is slowed down: for one account, for one address, and together.

    An address may be a whole centre, so it gets more attempts than one person.
    """
    login = login.strip()
    limits = {
        f"login:{address}:{login}": 10,
        f"login:{login}": 50,
        f"login:{address}": 100,
    }
    try:
        for name, limit in limits.items():
            if await attempts(name) >= limit:
                raise ApiError(ErrorCode.TOO_MANY_ATTEMPTS)
        user = await authenticate(session, login, password)
        if user is None:
            for name in limits:
                await count_attempt(name, 15 * 60)
            raise ApiError(
                ErrorCode.WRONG_PASSWORD, headers={"WWW-Authenticate": "Bearer"}
            )
    except RedisError as error:
        raise ApiError(ErrorCode.SESSION_STORE_DOWN) from error
    return user


async def log_in_with_code(
    session: AsyncSession, address: str, phone: str, code: str
) -> User:
    name = f"login:{address}"
    try:
        if await attempts(name) >= 100:
            raise ApiError(ErrorCode.TOO_MANY_ATTEMPTS)
        if not await use_code(phone, code):
            await count_attempt(name, 15 * 60)
            raise ApiError(ErrorCode.WRONG_CODE)
    except RedisError as error:
        raise ApiError(ErrorCode.SESSION_STORE_DOWN) from error
    statement = select(User).where(User.phone_number == phone, User.is_active)
    user = (await session.exec(statement)).first()
    if user is None:  # dismissed since the code was sent
        raise ApiError(ErrorCode.WRONG_CODE)
    user.last_login_at = clock.now()
    return user


async def authenticate(session: AsyncSession, login: str, password: str) -> User | None:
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


async def memberships(
    user_id: uuid.UUID, within: uuid.UUID | None = None
) -> list[MembershipSummary]:
    """All centres of a person. Needs a session that is not bound to one centre.

    `within`: the session was opened on the own address of this centre.
    """
    async with AsyncSessionLocal() as session:
        rows = await session.exec(
            membership_query()
            .where(User.id == user_id, *([Centre.id == within] if within else []))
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
    user: User,
    membership_id: uuid.UUID | None = None,
    role_id: uuid.UUID | None = None,
    expires_in: timedelta | None = None,
    *,
    by_code: bool = False,
    within: uuid.UUID | None = None,
) -> str:
    """A token for one membership, the oldest one by default.

    `within` stays in the token: neither it nor what follows from it opens another
    centre, wherever it is used. See apps/brand/hosts.py.
    """
    available = await memberships(user.id, within)
    if not available:
        code = ErrorCode.NOT_OF_THIS_CENTRE if within else ErrorCode.NO_ACTIVE_CENTRE
        raise ApiError(code)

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
            "sub": str(user.id),
            "password": password_version(user),
            "membership": str(chosen.membership_id),
            "role": str(role_id) if role_id else None,
            **({"code_at": int(clock.now().timestamp())} if by_code else {}),
            **({"within": str(within)} if within else {}),
        },
        expires_in,
    )


def within_of(token: str) -> uuid.UUID | None:
    """The only centre that this session may be in."""
    found = (decode_token("api", token) or {}).get("within")
    return uuid.UUID(found) if found else None


def can_set_password(user: User, token: str) -> bool:
    """Without the old one: there is none, or the bot has just said who this is.

    A session lasts two weeks. Somebody who finds it open later must not be able to
    take the account away.
    """
    code_at = (decode_token("api", token) or {}).get("code_at", 0)
    is_fresh = clock.now().timestamp() - code_at < 15 * 60
    return user.password_hash is None or is_fresh


async def change_password(tenant: Tenant, token: str, data: PasswordInput) -> None:
    """Every other session of this person ends."""
    user = tenant.user
    if not can_set_password(user, token) and not (
        data.current and await verify_password(data.current, user.password_hash)
    ):
        raise ApiError(ErrorCode.WRONG_CURRENT_PASSWORD)
    set_password(user, data.new)
    await save(tenant.session, user)
