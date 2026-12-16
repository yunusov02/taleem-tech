"""Every API route, so access tests also cover endpoints added later."""

import re

from fastapi.routing import APIRoute

from apps.routes import API_PREFIX
from main import app

# The only endpoints that work without a token. Adding one here is a decision.
PUBLIC = {("POST", "/auth/token")}

ROUTES = [
    route
    for route in app.routes
    if isinstance(route, APIRoute) and route.path.startswith("/api/")
]
ALL = sorted(
    (method, route.path.removeprefix(API_PREFIX))
    for route in ROUTES
    for method in route.methods
)
PROTECTED = [r for r in ALL if r not in PUBLIC]
WITH_ID = [r for r in PROTECTED if "{" in r[1]]
GET = [r for r in PROTECTED if r[0] == "GET"]
LISTS = [path for _, path in GET if "{" not in path]


def fill(path: str, ids: dict[str, str]) -> str:
    """Put real ids into the path. A new parameter name fails loudly."""
    if path.startswith("/cash-entries"):
        ids = {**ids, "entry_id": ids["cash_entry_id"]}
    return re.sub(r"\{(\w+)\}", lambda m: {**ids, "day": "2026-12-15"}[m[1]], path)


def fill_with(path: str, value) -> str:
    return re.sub(r"\{\w+\}", str(value), path)
