"""Vacancies, their public form, and the people who answer."""

import pytest

from apps.messaging.models import Message
from apps.types import MessageKind, RoleCode
from apps.worker import send_all
from tests.test_messages import messages, world  # noqa: F401


@pytest.fixture
async def hr(own, log_in):
    return await log_in(own, RoleCode.HR)


@pytest.fixture
async def vacancy(hr) -> dict:
    body = {
        "title": "Ingliz tili ustozi",
        "description": "IELTS 7+",
        "pay": "5–7 mln so'm",
    }
    answer = await hr.post("/vacancies", json=body)
    assert answer.status_code == 201, answer.text
    return answer.json()


def form_of(vacancy: dict) -> str:
    return f"/vacancy-forms/{vacancy['link'].rsplit('/', 1)[1]}"


PERSON = {"name": "Nodira Karimova", "phone_number": "90 123 45 67"}


async def test_somebody_applies(
    own,
    hr,
    vacancy,
    anonymous,
    session,
    world,  # noqa: F811
):
    path = form_of(vacancy)
    form = (await anonymous.get(path)).json()
    assert form == {
        "centre": "own",
        "phone": None,
        "title": "Ingliz tili ustozi",
        "description": "IELTS 7+",
        "pay": "5–7 mln so'm",
        "branch": None,
    }
    sent = await anonymous.post(path, json={**PERSON, "about": "IELTS 7.5"})
    assert sent.status_code == 204, sent.text
    # The same person again: one card with both texts.
    for about in ("3 yil tajriba", "3 yil tajriba"):
        await anonymous.post(path, json={**PERSON, "about": about})
    query = f"/candidates?vacancy_id={vacancy['id']}"
    [candidate] = (await hr.get(query)).json()["items"]
    assert candidate["phone_number"] == "+998901234567"
    assert candidate["about"] == "IELTS 7.5\n3 yil tajriba"
    assert (candidate["stage"], candidate["vacancy"]["id"]) == ("new", vacancy["id"])

    await send_all()
    await send_all()
    news = await messages(session, Message.kind == MessageKind.NEW_CANDIDATE)
    assert len(news) == 2  # HR and the manager
    assert "Nodira Karimova, +998901234567" in news[0].text


async def test_robots_and_closed_vacancies(hr, vacancy, anonymous):
    path = form_of(vacancy)
    robot = {**PERSON, "website": "http://spam.example"}
    assert (await anonymous.post(path, json=robot)).status_code == 204
    query = f"/candidates?vacancy_id={vacancy['id']}"
    assert (await hr.get(query)).json()["total"] == 0

    await hr.patch(f"/vacancies/{vacancy['id']}", json={"is_open": False})
    for answer in (await anonymous.get(path), await anonymous.post(path, json=PERSON)):
        assert answer.json()["code"] == "link_closed"
    await hr.patch(f"/vacancies/{vacancy['id']}", json={"is_open": True})
    await hr.delete(f"/vacancies/{vacancy['id']}")
    assert (await anonymous.get(path)).json()["code"] == "link_closed"


async def test_the_way_of_a_candidate(own, hr, vacancy):
    body = {**PERSON, "vacancy_id": vacancy["id"], "notes": "Tanishdan"}
    candidate = (await hr.post("/candidates", json=body)).json()
    again = await hr.post("/candidates", json=body)
    assert again.json()["code"] == "already_exists"
    path = f"/candidates/{candidate['id']}"
    meeting = {"stage": "interview", "meeting_at": "2026-12-18T15:00+05:00"}
    assert (await hr.patch(path, json=meeting)).json()["stage"] == "interview"
    hired = (await hr.patch(path, json={"staff_id": own.ids["staff_id"]})).json()
    assert (hired["stage"], hired["staff_id"]) == ("hired", own.ids["staff_id"])

    [row] = [r for r in (await hr.get("/vacancies")).json() if r["id"] == vacancy["id"]]
    assert (row["candidates"], row["new"]) == (1, 0)
    assert (await hr.get("/candidates?stage=hired")).json()["total"] == 1
    assert (await hr.get("/candidates?q=karimova")).json()["total"] == 1


async def test_only_those_who_hire_see_candidates(own, log_in):
    for role in (RoleCode.TEACHER, RoleCode.ADMIN, RoleCode.MARKETING):
        client = await log_in(own, role)
        assert (await client.get("/candidates")).status_code == 403
        assert (await client.get("/vacancies")).status_code == 403


async def test_candidates_of_another_branch_are_hidden(own, hr, ceo, log_in, session):
    manager = own.staff[RoleCode.HR]
    places = {"branch_ids": [own.other_branch]}
    changed = await ceo.patch(f"/staff/{manager}", json=places)
    assert changed.status_code == 200, changed.text
    assert (await hr.get("/vacancies")).json() == []
    assert (await hr.get("/candidates")).json()["total"] == 0
    nowhere = await hr.post("/vacancies", json={"title": "Farrosh"})
    assert nowhere.json()["code"] == "no_branch_chosen"
    here = {"title": "Farrosh", "branch_id": own.other_branch}
    assert (await hr.post("/vacancies", json=here)).status_code == 201
