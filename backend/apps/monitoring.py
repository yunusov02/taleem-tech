"""Is the system alive, and what has broken."""

from typing import Any

import sentry_sdk
from fastapi import APIRouter
from sentry_sdk.integrations.httpx import HttpxIntegration
from sqlmodel import text

from apps.db.redis import RedisError, ping
from apps.db.session import SessionDependency
from apps.errors import ApiError, ErrorCode
from apps.settings import settings

router = APIRouter()


@router.get("")
async def health(session: SessionDependency) -> dict[str, str]:
    """For a monitor outside of the server: the database and Redis answer too."""
    await session.exec(text("SELECT 1"))
    try:
        await ping()
    except RedisError as error:
        raise ApiError(ErrorCode.SESSION_STORE_DOWN) from error
    return {"status": "ok"}


def without_query(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any]:
    """People are searched for by name and phone number."""
    event.get("request", {}).pop("query_string", None)
    return event


def start_monitoring() -> None:
    """Sends unexpected errors to Sentry, or to GlitchTip on a server of our own.

    Only the code that has failed goes there, never the data of students.
    """
    if settings.SENTRY_DSN:
        sentry_sdk.init(
            dsn=settings.SENTRY_DSN,
            send_default_pii=False,
            include_local_variables=False,
            max_request_body_size="never",
            before_send=without_query,
            # It would write down addresses, and the one of Telegram has our token.
            disabled_integrations=[HttpxIntegration],
        )
