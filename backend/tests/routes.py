"""Every API route, so access tests also cover endpoints added later."""

import re

from fastapi.routing import APIRoute

from apps.routes import API_PREFIX
from main import app

# The only endpoints that work without a token. Adding one here is a decision.
PUBLIC = {
    ("POST", "/auth/token"),
    ("POST", "/auth/session"),
    ("GET", "/auth/ways"),
    ("POST", "/auth/code"),
    ("POST", "/auth/session/code"),
    ("POST", "/applications"),
    ("GET", "/applications/{code}"),
    ("POST", "/applications/{code}"),
    ("GET", "/vacancy-forms/{code}"),
    ("POST", "/vacancy-forms/{code}"),
    ("GET", "/health"),
    ("GET", "/brand"),
    ("GET", "/logos/{logo_id}"),
    ("GET", "/prize-pictures/{picture_id}"),
    ("GET", "/site-pictures/{picture_id}"),
    ("GET", "/certificate-checks/{certificate_id}"),
    ("GET", "/doors/{key}"),
    ("POST", "/doors/{key}/arrivals"),
    ("POST", "/online/payme/{provider_id}"),
    ("POST", "/online/click/{provider_id}"),
    *(
        ("POST", f"/online/uzum/{{provider_id}}/{action}")
        for action in ("check", "create", "confirm", "reverse", "status")
    ),
    ("POST", "/phone-hook/{hook_key}"),
    ("GET", "/phone-hook/{hook_key}/who"),
    ("POST", "/telegram/session"),
    ("POST", "/telegram/webhook"),
}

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
# For students and parents: tests/test_telegram.py.
FAMILY = [r for r in ALL if r[1].startswith("/family/")]
PROTECTED = [r for r in ALL if r not in PUBLIC and r not in FAMILY]
WITH_ID = [r for r in PROTECTED if "{" in r[1]]
# They ask another service: tests/test_calls.py plays it.
OUTSIDE = {"/calls/{call_id}/recording"}
GET = [r for r in PROTECTED if r[0] == "GET" and r[1] not in OUTSIDE]
LISTS = [path for _, path in GET if "{" not in path]


# Queries that some lists cannot do without.
QUERY = {
    "/timetable/calendar": "?day_from=2026-12-01&day_to=2026-12-31",
    "/leads/same-phone": "?phone_number=901112233",
    "/imports/template": "?kind=students",
    "/chats/{conversation_id}/messages": "?before=9",
    "/contracts": "?student_id={student_id}",
    "/materials": "?group_id={group_id}",
    "/reports/list": "?kind=payments",
    "/timetable/free": "?branch_id={branch_id}&minutes=60&weekday=monday",
}


def fill(path: str, ids: dict[str, str]) -> str:
    """Put real ids into the path. A new parameter name fails loudly."""
    if path.startswith("/cash-entries"):
        ids = {**ids, "entry_id": ids["cash_entry_id"]}
    path += QUERY.get(path, "")
    return re.sub(r"\{(\w+)\}", lambda m: {**ids, "day": "2026-12-15"}[m[1]], path)


def fill_with(path: str, value) -> str:
    return re.sub(r"\{\w+\}", str(value), path)
