"""Passwords and tokens."""

import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import HTTPException, status
from fastapi.concurrency import run_in_threadpool
from jwt.exceptions import InvalidTokenError

from apps.db.redis import RedisError, is_token_revoked, revoke_token
from apps.settings import jwt_settings, pwd_context


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


async def verify_password(password: str, password_hash: str | None) -> bool:
    """bcrypt takes a while on purpose, so it runs outside the event loop.

    A missing account takes just as long: the answer does not reveal whether it exists.
    """
    if password_hash is None:
        await run_in_threadpool(pwd_context.dummy_verify)
        return False
    return await run_in_threadpool(pwd_context.verify, password, password_hash)


def create_token(kind: str, data: dict, expires_in: timedelta | None = None) -> str:
    """`kind` ("api" or "admin") keeps the two sorts of tokens apart."""
    lifetime = expires_in or timedelta(
        minutes=jwt_settings.ACCESS_TOKEN_EXPIRES_MINUTES
    )
    payload = {
        **data,
        "kind": kind,
        "jti": str(uuid.uuid4()),  # lets a single session be revoked on logout
        "exp": datetime.now(timezone.utc) + lifetime,
    }
    return jwt.encode(
        payload, jwt_settings.SECRET_KEY, algorithm=jwt_settings.ALGORITHM
    )


def decode_token(kind: str, token: str) -> dict | None:
    """The payload, or None if the token is malformed, tampered with or expired."""
    try:
        payload = jwt.decode(
            token,
            jwt_settings.SECRET_KEY,
            algorithms=[jwt_settings.ALGORITHM],
            options={"require": ["exp", "jti"]},
        )
    except InvalidTokenError:
        return None
    return payload if payload.get("kind") == kind else None


async def read_token(token: str) -> dict | None:
    """Like decode_token, but also None for a token that was logged out."""
    payload = decode_token("api", token)
    if payload is None:
        return None

    try:
        revoked = await is_token_revoked(payload["jti"])
    except RedisError as error:
        # Without the store a logged-out token would be accepted again.
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Session store is unavailable"
        ) from error

    return None if revoked else payload


async def revoke(token: str) -> None:
    payload = decode_token("api", token)
    if payload is not None:
        await revoke_token(payload["jti"], payload["exp"])
