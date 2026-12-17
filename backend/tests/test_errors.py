"""Every error has the same shape and a code that the interface can translate."""

from pathlib import Path

import httpx
import pytest

from apps.errors import ErrorCode
from main import app

SHAPE = {"code", "message", "details", "fields"}


@pytest.mark.parametrize(
    "method, path, body, status, code",
    [
        ("GET", "/nowhere", None, 404, "not_found"),
        ("DELETE", "/auth/me", None, 405, "method_not_allowed"),
        ("GET", "/students/{unknown}", None, 404, "not_found"),
        ("GET", "/students/abc", None, 422, "invalid_input"),
        ("POST", "/students/{student_id}/ledger", {}, 422, "invalid_input"),
        ("DELETE", "/students/{student_id}", None, 409, "student_in_group"),
        ("DELETE", "/staff/{ceo}", None, 403, "own_job"),
        ("POST", "/branches", {"name": "Main"}, 409, "already_exists"),
    ],
)
async def test_one_shape(ceo, own, method, path, body, status, code):
    ids = {**own.ids, "unknown": own.centre_id, "ceo": own.staff["ceo"]}
    response = await ceo.request(method, path.format(**ids), json=body)
    assert (response.status_code, response.json()["code"]) == (status, code)
    assert response.json().keys() == SHAPE


async def test_anonymous_and_wrong_password(anonymous, own):
    response = await anonymous.get("/students")
    assert (response.status_code, response.json()["code"]) == (401, "unauthorized")
    form = {"username": "own-ceo", "password": "wrong"}
    response = await anonymous.post("/auth/token", data=form)
    assert (response.status_code, response.json()["code"]) == (401, "wrong_password")


async def test_invalid_fields_are_named(ceo, own):
    guardian = {"full_name": "Mother", "phone_number": "12"}
    body = {"first_name": "A", "guardians": [guardian], "age": 5}
    response = await ceo.post("/students", json=body)
    fields = {field["field"]: field["message"] for field in response.json()["fields"]}
    assert fields["guardians.0.phone_number"] == "Not a valid phone number"
    assert fields.keys() >= {"first_name", "last_name", "branch_id", "age"}


async def test_unexpected_error_tells_nothing(own, monkeypatch, log_in):
    def broken(*args):
        raise RuntimeError("secret detail")

    ceo = await log_in(own)
    monkeypatch.setattr("apps.branch.routes.paginate", broken)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://localhost/api/v1", headers=ceo.headers
    ) as client:
        response = await client.get("/branches")
    assert (response.status_code, response.json()["code"]) == (500, "internal_error")
    assert "secret" not in response.text


def test_every_code_is_used():
    files = [p for p in Path("apps").rglob("*.py")]
    code = "\n".join(path.read_text() for path in files)
    unused = [c.name for c in ErrorCode if f"ErrorCode.{c.name}" not in code]
    assert not unused


def test_errors_are_described_for_the_client():
    api = app.openapi()
    assert "HTTPValidationError" not in api["components"]["schemas"]
    assert set(api["components"]["schemas"]["ErrorCode"]["enum"]) == set(ErrorCode)
