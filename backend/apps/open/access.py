"""Lets a program in by its key. It sees one centre and what its key allows."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated, Any

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.permissions import Permission
from apps.centre.models import Centre
from apps.db.redis import RedisError, count_attempt
from apps.db.session import Scope, SessionDependency, enter_centre
from apps.errors import ApiError, ErrorCode
from apps.open.models import ApiKey

BEGINS = "tizm_"  # so that a key is recognised when it lies where it should not
PER_MINUTE = 120
SEEN_EVERY = timedelta(minutes=5)

bearer = HTTPBearer(auto_error=False, description="The key from the settings of Tizm")


def new_key() -> str:
    return BEGINS + secrets.token_urlsafe(32)


def hash_key(key: str) -> str:
    """It is long and random: there is nothing to slow down."""
    return hashlib.sha256(key.encode()).hexdigest()


@dataclass(frozen=True)
class Program:
    session: AsyncSession
    centre: Centre
    key: ApiKey

    @property
    def allowed(self) -> frozenset[str]:
        return frozenset(self.key.permissions)

    def can(self, permission: Permission) -> bool:
        return permission.value in self.allowed


async def get_program(
    session: SessionDependency,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Program:
    if credentials is None or not credentials.credentials.startswith(BEGINS):
        raise _unknown()
    statement = (
        select(ApiKey, Centre)
        .join(Centre, Centre.id == ApiKey.centre_id)
        .where(
            ApiKey.key_hash == hash_key(credentials.credentials),
            ApiKey.ended_at.is_(None),
            Centre.is_active,
            Centre.deleted_at.is_(None),
        )
    )
    found = (await session.exec(statement)).first()
    if found is None:
        raise _unknown()
    key, centre = found
    try:
        if await count_attempt(f"open-api:{key.id}", 60) > PER_MINUTE:
            headers = {"Retry-After": "60"}
            raise ApiError(ErrorCode.TOO_MANY_ATTEMPTS, headers=headers)
    except RedisError as error:
        raise ApiError(ErrorCode.SESSION_STORE_DOWN) from error
    if key.used_at is None or key.used_at < clock.now() - SEEN_EVERY:
        key.used_at = clock.now()
        await session.commit()
    # The journal of changes names the key: nobody has done it by hand.
    await enter_centre(session, Scope(key.centre_id, roles=(f"API: {key.name}",)))
    return Program(session, centre, key)


def _unknown() -> ApiError:
    headers = {"WWW-Authenticate": "Bearer"}
    return ApiError(ErrorCode.KEY_UNKNOWN, headers=headers)


ProgramDependency = Annotated[Program, Depends(get_program)]


def may(permission: Permission) -> Any:
    """What the key needs for an endpoint."""

    async def check(program: ProgramDependency) -> None:
        if not program.can(permission):
            raise ApiError(ErrorCode.KEY_NOT_ALLOWED, permission=permission.value)

    return Depends(check)
