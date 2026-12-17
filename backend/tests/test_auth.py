"""Logging in and out, changing centres and roles, and what each role may do."""

import uuid
from datetime import timedelta

import httpx
import pytest
from sqlmodel import select

import apps.db.redis as redis_module
from apps.auth.permissions import DEFAULT_ROLES, Permission
from apps.auth.security import create_token
from apps.auth.tenancy import PermissionCheck
from apps.types import RoleCode
from apps.users.models import User
from main import app
from tests import routes


async def log_in(client, username, password="password"):
    form = {"username": username, "password": password}
    return await client.post("/auth/token", data=form)


def bearer(token: str) -> dict:
    return {"headers": {"Authorization": f"Bearer {token}"}}


@pytest.mark.parametrize("login", ["own-ceo", "+998901000000", "90 100 00 00"])
async def test_log_in_by_username_or_phone(anonymous, own, login, session):
    response = await log_in(anonymous, login)
    assert response.status_code == 200
    me = await anonymous.get("/auth/me", **bearer(response.json()["access_token"]))
    assert me.json()["user"]["username"] == "own-ceo"
    assert me.json()["centre"] == {
        "id": own.centre_id,
        "name": "own",
        "logo_url": None,
        "colour": "blue",
        "uses_coins": False,
        "has_phone_line": True,
        "uses_assistant": False,
    }
    statement = select(User.last_login_at).where(User.username == "own-ceo")
    assert (await session.exec(statement)).one() is not None


@pytest.mark.parametrize(
    "login, password", [("own-ceo", "wrong"), ("nobody", "password"), ("'", "")]
)
async def test_wrong_credentials(anonymous, own, login, password):
    response = await log_in(anonymous, login, password)
    assert response.status_code in (401, 422)
    assert "access_token" not in response.text


async def test_tokens_that_do_not_work(anonymous, own):
    ids = {"membership": own.staff[RoleCode.CEO], "sub": str(uuid.uuid4())}
    tokens = [
        "garbage",
        create_token("api", ids, timedelta(seconds=-1)),
        create_token("admin", ids),
        create_token("api", {**ids, "membership": str(uuid.uuid4())}),
        create_token("api", {**ids, "membership": "x"}),
        create_token("api", {}),
    ]
    for token in tokens:
        response = await anonymous.get("/auth/me", **bearer(token))
        assert response.status_code == 401, token


async def test_log_out_ends_only_this_session(own, log_in):
    first, second = await log_in(own), await log_in(own)
    assert (await first.post("/auth/logout")).status_code == 204
    assert (await first.get("/auth/me")).status_code == 401
    assert (await second.get("/auth/me")).status_code == 200


async def test_no_session_store_means_no_access(ceo, monkeypatch):
    class Broken:
        async def exists(self, *args):
            raise redis_module.RedisError

    monkeypatch.setattr(redis_module, "token_blocklist", Broken())
    assert (await ceo.get("/auth/me")).status_code == 503


async def test_dismissed_person_is_locked_out_at_once(ceo, own, log_in):
    teacher = await log_in(own, RoleCode.TEACHER)
    path = f"/staff/{own.staff[RoleCode.TEACHER]}"
    assert (await ceo.patch(path, json={"is_active": False})).status_code == 200
    assert (await teacher.get("/auth/me")).status_code == 401


async def test_person_in_two_centres(anonymous, ceo, own, foreign, log_in):
    """A teacher of `foreign` gets a second job in `own`."""
    body = {"phone_number": "+998902000004", "role_ids": [own.roles[RoleCode.ADMIN]]}
    statement_owner = await log_in(foreign, RoleCode.TEACHER)
    phone = (await statement_owner.get("/auth/me")).json()["user"]["phone_number"]
    body["phone_number"] = phone
    added = await ceo.post("/staff/existing", json=body)
    assert added.status_code == 201, added.text

    client = await log_in(foreign, RoleCode.TEACHER)
    me = (await client.get("/auth/me")).json()
    assert me["centre"]["name"] == "foreign"  # the first one is the default
    assert [m["centre"]["name"] for m in me["memberships"]] == ["foreign", "own"]

    target = next(m for m in me["memberships"] if m["centre"]["name"] == "own")
    switched = await client.post(
        "/auth/switch", json={"membership_id": target["membership_id"]}
    )
    token = switched.json()["access_token"]
    me = (await anonymous.get("/auth/me", **bearer(token))).json()
    assert (me["centre"]["name"], me["roles"][0]["name"]) == ("own", "Administrator")
    students = (await anonymous.get("/students", **bearer(token))).json()
    assert own.free_student in str(students) and foreign.free_student not in str(
        students
    )

    stranger = {"membership_id": own.staff[RoleCode.CEO]}
    assert (await client.post("/auth/switch", json=stranger)).status_code == 404
    # Neither centre may now change the name and phone number behind the other's back.
    path = f"/staff/{added.json()['id']}"
    assert (await ceo.patch(path, json={"first_name": "Other"})).status_code == 403
    assert (await ceo.patch(path, json={"is_active": False})).status_code == 200


async def test_one_person_with_two_roles(ceo, own, anonymous, log_in):
    person = own.staff[RoleCode.TEACHER]
    roles = [own.roles[RoleCode.TEACHER], own.roles[RoleCode.FINANCE]]
    response = await ceo.patch(f"/staff/{person}", json={"role_ids": roles})
    assert response.status_code == 200

    both = await log_in(own, RoleCode.TEACHER)
    me = (await both.get("/auth/me")).json()
    assert {"attendance.mark", "finance.read"} <= set(me["permissions"])
    assert me["own_groups_only"] is False

    body = {"membership_id": person, "role_id": roles[0]}
    token = (await both.post("/auth/switch", json=body)).json()["access_token"]
    me = (await anonymous.get("/auth/me", **bearer(token))).json()
    assert "finance.read" not in me["permissions"]
    assert me["own_groups_only"] is True
    assert (await anonymous.get("/cash-entries", **bearer(token))).status_code == 403

    body["role_id"] = own.roles[RoleCode.CEO]
    assert (await both.post("/auth/switch", json=body)).status_code == 404


# --- the browser ----------------------------------------------------------


@pytest.fixture
async def browser(own):
    """Keeps cookies, like a real one. Cookies marked Secure need https."""
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://localhost/api/v1"
    ) as client:
        body = {"login": "own-ceo", "password": "password"}
        assert (await client.post("/auth/session", json=body)).status_code == 204
        yield client


async def csrf(client) -> dict:
    return {"X-CSRF-Token": (await client.get("/auth/me")).json()["csrf_token"]}


async def test_cookie_is_out_of_reach_of_scripts(anonymous, own):
    body = {"login": "+998901000000", "password": "password"}
    response = await anonymous.post("/auth/session", json=body)
    cookie = response.headers["set-cookie"]
    assert {"HttpOnly", "Secure", "SameSite=strict"} <= set(cookie.split("; "))
    assert response.content == b""


async def test_changes_need_the_csrf_token(browser, own):
    assert (await browser.get("/students")).status_code == 200
    path, body = f"/rooms/{own.ids['room_id']}", {"name": "Changed"}
    for headers in ({}, {"X-CSRF-Token": "guess"}):
        response = await browser.patch(path, json=body, headers=headers)
        assert (response.status_code, response.json()["code"]) == (403, "csrf")
    headers = await csrf(browser)
    assert (await browser.patch(path, json=body, headers=headers)).status_code == 200


async def test_csrf_token_of_another_session_is_useless(browser, own, log_in):
    other = await csrf(await log_in(own))
    path = f"/rooms/{own.ids['room_id']}"
    response = await browser.patch(path, json={"name": "X"}, headers=other)
    assert response.status_code == 403


async def test_browser_logs_out_and_switches(browser, own):
    me = (await browser.get("/auth/me")).json()
    old = browser.cookies["tizm_session"]
    body = {"membership_id": me["membership_id"], "role_id": me["roles"][0]["id"]}
    headers = await csrf(browser)
    response = await browser.put("/auth/session", json=body, headers=headers)
    assert response.status_code == 204
    assert browser.cookies["tizm_session"] != old
    headers = await csrf(browser)
    assert (await browser.delete("/auth/session", headers=headers)).status_code == 204
    assert "tizm_session" not in browser.cookies
    assert (await browser.get("/auth/me")).status_code == 401


# --- passwords ------------------------------------------------------------


async def test_new_password_ends_other_sessions(browser, own, log_in, anonymous):
    other = await log_in(own)
    body = {"current": "wrong", "new": "new password "}
    headers = await csrf(browser)
    response = await browser.put("/auth/password", json=body, headers=headers)
    assert (response.status_code, response.json()["code"]) == (
        400,
        "wrong_current_password",
    )
    body["current"] = "password"
    response = await browser.put("/auth/password", json=body, headers=headers)
    assert response.status_code == 204, response.text
    assert (await browser.get("/auth/me")).status_code == 200
    assert (await other.get("/auth/me")).status_code == 401
    for password, status in (
        ("password", 401),
        ("new password", 401),  # the space at the end counts
        ("new password ", 204),
    ):
        body = {"login": "own-ceo", "password": password}
        response = await anonymous.post("/auth/session", json=body)
        assert response.status_code == status, password


async def test_forgotten_password_of_a_colleague(ceo, own, log_in, anonymous):
    teacher = await log_in(own, RoleCode.TEACHER)
    path = f"/staff/{own.staff[RoleCode.TEACHER]}/password"
    body = {"password": "something new"}
    assert (await teacher.put(path, json=body)).status_code == 403
    assert (await ceo.put(path, json={"password": "short"})).status_code == 422
    assert (await ceo.put(path, json=body)).status_code == 204
    assert (await teacher.get("/auth/me")).status_code == 401
    login = {"login": "own-teacher", "password": "something new"}
    assert (await anonymous.post("/auth/session", json=login)).status_code == 204

    hr = await log_in(own, RoleCode.HR)
    director = f"/staff/{own.staff[RoleCode.CEO]}/password"
    assert (await hr.put(director, json=body)).status_code == 403
    log = await ceo.get("/audit-log", params={"limit": 100})
    assert "$2b$" not in log.text  # no hash, not even in the log


async def test_guessing_is_slowed_down(anonymous, own):
    body = {"login": "own-ceo", "password": "wrong"}
    for _ in range(10):
        assert (await anonymous.post("/auth/session", json=body)).status_code == 401
    body["password"] = "password"
    response = await anonymous.post("/auth/session", json=body)
    assert (response.status_code, response.json()["code"]) == (429, "too_many_attempts")
    other = {"login": "own-hr", "password": "password"}  # colleagues are not punished
    assert (await anonymous.post("/auth/session", json=other)).status_code == 204


# --- roles ----------------------------------------------------------------


@pytest.mark.parametrize("role", list(RoleCode))
async def test_role_matrix(own, log_in, role):
    """403 exactly where the role has no permission, on every route."""
    client = await log_in(own, role)
    allowed = DEFAULT_ROLES[role].permissions
    wrong = []
    for route in routes.ROUTES:
        checks = [
            d.call.permissions
            for d in route.dependant.dependencies
            if isinstance(d.call, PermissionCheck)
        ]
        for method in route.methods:
            path = route.path.removeprefix(routes.API_PREFIX)
            if path in ("/auth/token", "/auth/logout", "/auth/session"):
                continue
            url = routes.fill_with(path.replace("{day}", "2026-12-01"), uuid.uuid4())
            status = (await client.request(method, url)).status_code
            may = all(set(check) & allowed for check in checks)
            if (status == 403) is may or status >= 500:
                wrong.append((method, path, status))
    assert not wrong


EVERYDAY = {RoleCode.CEO, RoleCode.MANAGER, RoleCode.ADMIN}
MONEY = {RoleCode.CEO, RoleCode.MANAGER, RoleCode.FINANCE}


@pytest.mark.parametrize(
    "method, path, roles",
    [
        ("POST", "/payments", EVERYDAY | MONEY),
        ("POST", "/payments/refund", MONEY),
        ("POST", "/payments/{id}/cancel", MONEY),
        ("POST", "/students/{id}/ledger", MONEY),
        ("POST", "/enrollments/{id}/discounts", MONEY),
        ("GET", "/cash-entries", MONEY),
        ("GET", "/payrolls", {RoleCode.CEO, RoleCode.FINANCE, RoleCode.HR}),
        ("POST", "/payrolls/{id}/pay", {RoleCode.CEO, RoleCode.FINANCE}),
        ("POST", "/staff", {RoleCode.CEO, RoleCode.HR}),
        ("POST", "/roles", {RoleCode.CEO}),
        ("PATCH", "/centre/settings", {RoleCode.CEO}),
        ("GET", "/audit-log", {RoleCode.CEO}),
        ("POST", "/students", EVERYDAY),
        ("PUT", "/lessons/{id}/attendance", EVERYDAY | {RoleCode.TEACHER}),
        ("POST", "/leads", EVERYDAY | {RoleCode.MARKETING}),
    ],
)
def test_who_may_do_what(method, path, roles):
    """Written by hand, so that a wrong permission on a route does not go unnoticed."""
    for route in routes.ROUTES:
        template = routes.fill_with(route.path.removeprefix(routes.API_PREFIX), "{id}")
        if template == path and method in route.methods:
            [check] = [
                d.call
                for d in route.dependant.dependencies
                if isinstance(d.call, PermissionCheck)
            ]
            found = {
                code
                for code, role in DEFAULT_ROLES.items()
                if set(check.permissions) & role.permissions
            }
            assert found == roles
            return
    pytest.fail("No such route")


async def test_permissions_are_changed_in_the_database(ceo, own, log_in):
    marketing = await log_in(own, RoleCode.MARKETING)
    assert (await marketing.get("/students")).status_code == 403
    path = f"/roles/{own.roles[RoleCode.MARKETING]}"
    body = {"permissions": ["leads.read", "students.read"]}
    assert (await ceo.patch(path, json=body)).status_code == 200
    assert (await marketing.get("/students")).status_code == 200  # the same token
    assert (await marketing.post("/leads", json={})).status_code == 403


async def test_own_role(ceo, own):
    body = {"name": "Qabulxona", "permissions": ["leads.read"]}
    role = (await ceo.post("/roles", json=body)).json()
    assert (await ceo.post("/roles", json=body)).status_code == 409
    assert (
        await ceo.post("/roles", json={"name": "X1", "permissions": ["fly"]})
    ).status_code == 422
    person = f"/staff/{own.staff[RoleCode.TEACHER]}"
    await ceo.patch(person, json={"role_ids": [role["id"]]})
    assert (await ceo.delete(f"/roles/{role['id']}")).status_code == 409
    await ceo.patch(person, json={"role_ids": [own.roles[RoleCode.TEACHER]]})
    assert (await ceo.delete(f"/roles/{role['id']}")).status_code == 204


async def test_built_in_roles_stay(ceo, own):
    director = f"/roles/{own.roles[RoleCode.CEO]}"
    assert (await ceo.patch(director, json={"permissions": []})).status_code == 403
    assert (await ceo.delete(f"/roles/{own.roles[RoleCode.HR]}")).status_code == 409


async def test_nobody_gives_more_than_they_have(ceo, own, log_in):
    hr_role = own.roles[RoleCode.HR]
    permissions = [p.value for p in DEFAULT_ROLES[RoleCode.HR].permissions]
    body = {"permissions": [*permissions, Permission.ROLES_MANAGE.value]}
    assert (await ceo.patch(f"/roles/{hr_role}", json=body)).status_code == 200

    hr = await log_in(own, RoleCode.HR)
    body = {"name": "Super", "permissions": ["finance.manage"]}
    assert (await hr.post("/roles", json=body)).status_code == 403
    own_role = {"permissions": [*body["permissions"], *permissions]}
    assert (await hr.patch(f"/roles/{hr_role}", json=own_role)).status_code == 403


async def test_hr_cannot_touch_the_director(own, log_in):
    hr = await log_in(own, RoleCode.HR)
    director = f"/staff/{own.staff[RoleCode.CEO]}"
    assert (await hr.patch(director, json={"first_name": "New"})).status_code == 403
    assert (await hr.delete(director)).status_code == 403

    ceo_role = {"role_ids": [own.roles[RoleCode.CEO]]}
    myself = f"/staff/{own.staff[RoleCode.HR]}"
    assert (await hr.patch(myself, json=ceo_role)).status_code == 403
    teacher = f"/staff/{own.staff[RoleCode.TEACHER]}"
    assert (await hr.patch(teacher, json=ceo_role)).status_code == 403
    admin_role = {"role_ids": [own.roles[RoleCode.ADMIN]]}
    assert (await hr.patch(teacher, json=admin_role)).status_code == 200
    assert (await hr.patch(myself, json={"first_name": "Me"})).status_code == 200
