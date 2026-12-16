"""Who may do what until configurable permissions arrive in stage 1."""

import pytest

from apps.types import UserTypes as U

API = "/api/v1"

ALLOWED = {
    ("GET", "/payments/"): {U.CEO, U.MANAGER, U.ADMIN, U.FINANCE},
    ("GET", "/invoices/"): {U.CEO, U.MANAGER, U.FINANCE},
    ("GET", "/expenses/"): {U.CEO, U.MANAGER, U.FINANCE},
    ("GET", "/salaries/"): {U.CEO, U.FINANCE, U.HR},
    ("GET", "/leads/"): {U.CEO, U.MANAGER, U.ADMIN, U.MARKETING},
    ("GET", "/groups/"): {U.CEO, U.MANAGER, U.ADMIN, U.TEACHER},
    ("GET", "/users/"): {U.CEO, U.HR, U.FINANCE},
}


@pytest.mark.parametrize("title", list(U))
async def test_role_matrix(own, client_for, title):
    client = await client_for(own.users[title])
    for (method, path), allowed in ALLOWED.items():
        response = await client.request(method, API + path)
        expected = 200 if title in allowed else 403
        assert response.status_code == expected, f"{title} {method} {path}"


async def test_administrator_takes_payments_but_cannot_cancel_them(own, client_for):
    admin = await client_for(own.users[U.ADMIN])
    body = dict(
        amount="1000", type="cash", student_id=own.ids["student_id"],
        branch_id=own.ids["branch_id"],
    )
    assert (await admin.post(f"{API}/payments/", json=body)).status_code == 201
    url = f"{API}/payments/{own.ids['payment_id']}"
    assert (await admin.post(f"{url}/cancel")).status_code == 403
    assert (await admin.put(url, json={"amount": "1", "type": "cash"})).status_code == 403


def new_user(own, title):
    return dict(
        first_name="New", last_name="User", username="new-user",
        password="secret-password", phone_number="+998901112233",
        title=title, centre_id=own.ids["centre_id"],
    )


async def test_teacher_cannot_create_users(own, client_for):
    teacher = await client_for(own.users[U.TEACHER])
    response = await teacher.post(f"{API}/users/", json=new_user(own, "teacher"))
    assert response.status_code == 403


@pytest.mark.parametrize("title", [U.CEO, U.HR])
async def test_nobody_can_create_a_second_ceo(own, client_for, title):
    client = await client_for(own.users[title])
    response = await client.post(f"{API}/users/", json=new_user(own, "ceo"))
    assert response.status_code == 403


async def test_hr_cannot_promote_or_edit_the_ceo(own, client_for):
    hr = await client_for(own.users[U.HR])
    body = new_user(own, "ceo")
    body.pop("password")
    promote = await hr.put(f"{API}/users/{own.ids['user_id']}", json=body)
    assert promote.status_code == 403
    body["title"] = "teacher"
    demote = await hr.put(f"{API}/users/{own.users[U.CEO].id}", json=body)
    assert demote.status_code == 403
