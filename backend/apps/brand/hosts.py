"""Under which name somebody has come: ours, or the own one of a centre.

On the address of a centre only this centre exists. Whoever rules over the name can read
everything that is sent to it, so nobody can take a session from there to another centre.
"""

import logging
import time
import uuid
from dataclasses import dataclass

from fastapi import Request
from sqlmodel import select
from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from apps.brand.models import CentreDomain
from apps.centre.models import Centre
from apps.db.session import AsyncSessionLocal
from apps.types import DomainState

logger = logging.getLogger(__name__)

REMEMBERED = 60.0  # seconds
# The panel of the platform and the doors for AI programs have one address: ours.
OPEN = ("/api/", "/c/")
ICONS = {
    "/icon.svg",
    "/icon-192.png",
    "/icon-512.png",
    "/icon-maskable.png",
    "/icon-apple.png",
}
PAGES = {"/", "/manifest.json"} | ICONS


@dataclass(frozen=True)
class Own:
    name: str
    centre_id: uuid.UUID


_known: dict[str, uuid.UUID] | None = None
_until = 0.0


def forget() -> None:
    """This process asks the database again. The others do so within a minute."""
    global _known
    _known = None


async def _ask() -> dict[str, uuid.UUID]:
    statement = (
        select(CentreDomain.name, CentreDomain.centre_id)
        .join(Centre, Centre.id == CentreDomain.centre_id)
        .where(
            CentreDomain.state != DomainState.WAITING_DNS,
            Centre.is_active,
            Centre.deleted_at.is_(None),
        )
    )
    async with AsyncSessionLocal() as session:
        return dict((await session.exec(statement)).all())


async def find(host: str) -> Own | None:
    global _known, _until
    if _known is None or time.monotonic() >= _until:
        _until = time.monotonic() + REMEMBERED  # meanwhile the others use the old list
        try:
            _known = await _ask()
        except Exception:
            logger.exception("The own addresses of centres were not read")
    centre_id = (_known or {}).get(host)
    return Own(host, centre_id) if centre_id else None


def own_of(request: Request) -> Own | None:
    """None: it is our own address."""
    return getattr(request.state, "own", None)


class KnownHosts:
    """Requests under any other name are refused."""

    def __init__(self, app: ASGIApp, ours: list[str]):
        self.app = app
        self.ours = set(ours)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        host = Headers(scope=scope).get("host", "").partition(":")[0].lower()
        if host in self.ours:
            await self.app(scope, receive, send)
            return
        own = await find(host)
        path = scope["path"]
        if own is None and "*" not in self.ours:
            answer = PlainTextResponse("Invalid host header", 400)
        elif own and not (path in PAGES or path.startswith(OPEN)):
            answer = PlainTextResponse("Not found", 404)
        else:
            if own:
                scope.setdefault("state", {})["own"] = own
            answer = self.app
        await answer(scope, receive, send)
