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


async def count_attempt(name: str, seconds: int) -> int:
    """Remember something that may not happen too often. How many there are now."""
    async with token_blocklist.pipeline() as pipe:
        pipe.incr(f"attempts:{name}")
        pipe.expire(f"attempts:{name}", seconds, nx=True)
        return (await pipe.execute())[0]


async def attempts(name: str) -> int:
    return int(await token_blocklist.get(f"attempts:{name}") or 0)


async def forget_attempts(name: str) -> None:
    await token_blocklist.delete(f"attempts:{name}")


async def keep(name: str, value: str, seconds: int) -> None:
    await token_blocklist.set(f"kept:{name}", value, ex=seconds)


async def kept(name: str) -> str | None:
    value = await token_blocklist.get(f"kept:{name}")
    return value.decode() if value else None


async def forget(name: str) -> bool:
    """Whether there was something to forget."""
    return bool(await token_blocklist.delete(f"kept:{name}"))


async def ping() -> None:
    await token_blocklist.ping()


async def is_token_revoked(jti: str) -> bool:
    return bool(await token_blocklist.exists(_key(jti)))
