from datetime import datetime, timezone

from redis.asyncio import Redis
from redis.exceptions import RedisError  # noqa: F401  (re-exported for callers)

from apps.settings import settings

token_blocklist = Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT, db=0)


def _key(jti: str) -> str:
    return f"revoked-token:{jti}"


async def revoke_token(jti: str, expires_at: int) -> None:
    """Block a token for exactly as long as it would still have been valid."""
    remaining = expires_at - int(datetime.now(timezone.utc).timestamp())
    if remaining > 0:
        await token_blocklist.set(_key(jti), "", ex=remaining)


async def is_token_revoked(jti: str) -> bool:
    return bool(await token_blocklist.exists(_key(jti)))
