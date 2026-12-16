"""Every API route, so access tests also cover endpoints added later."""

import re
import uuid

from fastapi.routing import APIRoute

from apps.routes import API_PREFIX
from main import app

# The only endpoints that work without a token. Adding one here is a decision.
PUBLIC = {("POST", f"{API_PREFIX}/auth/token")}

ALL = sorted(
    (method, route.path)
    for route in app.routes
    if isinstance(route, APIRoute) and route.path.startswith("/api/")
    for method in route.methods
)
PROTECTED = [r for r in ALL if r not in PUBLIC]
WITH_ID = [r for r in PROTECTED if "{" in r[1]]
GET_WITH_ID = [r for r in WITH_ID if r[0] == "GET"]
GET = [r for r in PROTECTED if r[0] == "GET"]


def fill(path: str, ids: dict[str, str]) -> str:
    """Put real ids into the path. A new parameter name fails loudly."""
    return re.sub(r"\{(\w+)\}", lambda m: ids[m[1]], path)


def fill_with(path: str, value) -> str:
    return re.sub(r"\{\w+\}", str(value), path)


def random_id() -> str:
    return str(uuid.uuid4())
