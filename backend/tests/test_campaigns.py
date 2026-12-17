"""Advertisements: their links, and who comes through them."""

import uuid

import pytest

from apps.settings import settings
from apps.telegram.routes import webhook_secret
from tests.test_money import Office

NEW = "+998935554433"


@pytest.fixture
async def office(ceo, own) -> Office:
    return Office(ceo, own)


@pytest.fixture
async def campaign(office, own) -> dict:
    body = {
        "name": "Yozgi chegirma",
        "source": "facebook",
        "branch_id": own.other_branch,
        "course_id": own.ids["course_id"],
        "budget": "500000",
    }
    return await office.call("POST", "/campaigns", body)


@pytest.fixture
def code(campaign) -> str:
    return campaign["form_link"].rpartition("/")[2]


async def leads(office, campaign) -> list[dict]:
    return (await office.call("GET", f"/leads?campaign_id={campaign['id']}"))["items"]


async def test_links(office, campaign, code, monkeypatch):
    assert campaign["form_link"] == f"https://tizm.qtest.uz/a/{code}"
    assert campaign["telegram_link"] is None
    monkeypatch.setattr(settings, "TELEGRAM_BOT_NAME", "tizm_bot")
    row = (await office.call("GET", "/campaigns"))["items"][0]
    assert row["telegram_link"] == f"https://t.me/tizm_bot?start={code}"

    path = f"/campaigns/{campaign['id']}"
    changed = await office.call("PATCH", path, {"name": "Qishki chegirma"})
    assert changed["form_link"] == campaign["form_link"]  # it is already in the posts
    body = {"starts_on": "2026-12-10", "ends_on": "2026-12-01"}
    error = await office.call("PATCH", path, body, expected=400)
    assert error["code"] == "wrong_dates"


async def test_form(office, own, campaign, code, anonymous):
    form = (await anonymous.get(f"/applications/{code}")).json()
    assert form == {"centre": "own", "phone": None, "course": "English"}

    body = {"name": "Nodira", "phone_number": "93 555 44 33", "comment": "Kechki guruh"}
    for sent in ({**body, "website": "http://spam"}, body):
        response = await anonymous.post(f"/applications/{code}", json=sent)
        assert response.status_code == 204, response.text
    (lead,) = await leads(office, campaign)
    assert (lead["name"], lead["phone_number"]) == ("Nodira", NEW)
    assert lead["source"] == "facebook" and lead["notes"] == "Kechki guruh"
    assert lead["branch"]["id"] == own.other_branch
    assert lead["campaign"] == {"id": campaign["id"], "name": "Yozgi chegirma"}
    assert lead["course"]["name"] == "English"
    assert lead["stage"]["id"] == own.stages[0]


async def test_numbers(office, own, campaign, code, anonymous):
    for number in ("935554433", "935554434"):
        body = {"name": "Nodira", "phone_number": number}
        await anonymous.post(f"/applications/{code}", json=body)
    lead = (await leads(office, campaign))[0]
    body = {"stage_id": own.stages[4]}
    await office.call("POST", f"/leads/{lead['id']}/stage", body)
    items = (await office.call("GET", "/campaigns"))["items"]
    numbers = {row["name"]: (row["leads"], row["students"]) for row in items}
    assert numbers == {"Yozgi chegirma": (2, 1), "Instagram": (0, 0)}


async def test_asking_again_is_the_same_lead(office, campaign, code, anonymous):
    body = {"name": "Nodira", "phone_number": NEW}
    for comment in ("Kechki guruh", "Kechki guruh", "Tezroq qo'ng'iroq qiling"):
        sent = {**body, "comment": comment}
        await anonymous.post(f"/applications/{code}", json=sent)
    (lead,) = await leads(office, campaign)
    assert lead["notes"] == "Kechki guruh\nTezroq qo'ng'iroq qiling"


async def test_closed_links(office, campaign, code, anonymous):
    await office.call("DELETE", f"/campaigns/{campaign['id']}")
    body = {"name": "Nodira", "phone_number": NEW}
    for link in (code, "unknown"):
        assert (await anonymous.get(f"/applications/{link}")).status_code == 404
        response = await anonymous.post(f"/applications/{link}", json=body)
        assert response.status_code == 404


async def test_too_many_forms(campaign, code, anonymous):
    body = {"name": "Nodira", "phone_number": NEW}
    answers = [
        (await anonymous.post(f"/applications/{code}", json=body)).status_code
        for _ in range(31)
    ]
    assert answers == [204] * 30 + [429]


async def test_mark_in_the_address_of_our_landing(
    office, own, foreign, campaign, code, anonymous, monkeypatch
):
    """utm_campaign counts only if it is a campaign of our own centre."""
    centre_id = uuid.UUID(own.centre_id)
    monkeypatch.setattr(settings, "APPLICATIONS_CENTRE_ID", centre_id)
    body = {"name": "Nodira", "phone_number": NEW, "centre_name": "Bilim"}
    sent = {**body, "campaign": "code-foreign"}
    assert (await anonymous.post("/applications", json=sent)).status_code == 204
    assert await leads(office, campaign) == []
    sent = {**body, "phone_number": "+998935554434", "campaign": code}
    assert (await anonymous.post("/applications", json=sent)).status_code == 204
    assert len(await leads(office, campaign)) == 1


# --- the same links in Telegram -------------------------------------------


@pytest.fixture
def tell(anonymous, monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "1:secret")

    async def tell(**content) -> dict:
        person = {"id": 77, "first_name": "Nodira", "language_code": "uz"}
        chat = {"id": 77, "type": "private"}
        message = {"from": person, "chat": chat, **content}
        response = await anonymous.post(
            "/telegram/webhook",
            json={"message": message},
            headers={"X-Telegram-Bot-Api-Secret-Token": webhook_secret()},
        )
        assert response.status_code == 200, response.text
        return response.json()

    return tell


async def test_start_link(office, campaign, code, tell):
    contact = {"user_id": 77, "phone_number": NEW}
    reply = await tell(text=f"/start {code}")
    assert "«own»" in reply["text"] and "keyboard" in reply["reply_markup"]
    assert await leads(office, campaign) == []
    reply = await tell(contact=contact)
    assert "«own» markaziga yuborildi" in reply["text"]
    (lead,) = await leads(office, campaign)
    assert (lead["name"], lead["phone_number"]) == ("Nodira", NEW)

    # The number is known now: the next link needs no more questions.
    reply = await tell(text="/start code-own")
    assert "yuborildi" in reply["text"]
    assert len(await leads(office, campaign)) == 1
    assert "Tizmni oching" in (await tell(text="/start unknown"))["text"]
    assert "Rahmat! Endi" in (await tell(contact=contact))["text"]
