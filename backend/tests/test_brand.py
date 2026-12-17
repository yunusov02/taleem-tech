"""A centre under its own name: the address, the sessions there, the logo and colour."""

import io
from datetime import timedelta

import httpx
import pytest
from PIL import Image
from sqlmodel import select

from apps import clock
from apps.auth.models import Membership, MembershipRole, Role
from apps.brand import hosts, service
from apps.brand.models import CentreDomain
from apps.centre.models import Centre
from apps.types import RoleCode
from main import app
from tests.conftest import TODAY
from tests.test_auth import bearer, csrf
from tests.test_site import filled

NAME = "ustoz.uz"
OURS = "192.0.2.1"
SETTINGS = "/centre/domain"


def at(host: str, **headers) -> httpx.AsyncClient:
    """Somebody who has opened this address."""
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url=f"https://{host}",
        headers=headers,
    )


async def choose(client, name: str = NAME) -> dict:
    response = await client.put(SETTINGS, json={"name": name})
    assert response.status_code == 200, response.text
    return response.json()


async def check(client) -> tuple[str, str | None]:
    response = await client.post(f"{SETTINGS}/check")
    assert response.status_code == 200, response.text
    return response.json()["state"], response.json()["problem"]


async def make_live(client, names, name: str = NAME) -> None:
    """What the centre and the server do together."""
    row = await choose(client, name)
    names[f"_tizm.{name}", "TXT"] = [row["records"][0]["value"]]
    names[name, "A"] = [OURS]
    assert await check(client) == ("waiting_certificate", None)
    await service.tell_result(name, is_live=True)
    hosts.forget()


# --- choosing a name ------------------------------------------------------


@pytest.mark.parametrize(
    "typed, stored",
    [
        ("ustoz.uz", "ustoz.uz"),
        (" HTTPS://CRM.Ustoz.uz/ ", "crm.ustoz.uz"),
        ("https://ustoz.uz/kurslar?x=1", "ustoz.uz"),
        ("устоз.uz", "xn--g1aka2cv.uz"),
    ],
)
async def test_names(ceo, typed, stored):
    row = await choose(ceo, typed)
    if stored.startswith("xn--"):
        assert row["name"].startswith("xn--") and row["name"].endswith(".uz")
    else:
        assert row["name"] == stored


@pytest.mark.parametrize(
    "name",
    [
        "ustoz",
        "info@ustoz.uz",
        "ustoz.uz:8000",
        "192.168.1.1",
        "localhost",
        "tizm.qtest.uz",
        "qtest.uz",
        "a..uz",
        "-a.uz",
        "a b.uz",
        "ustoz.uz;server_name",
        "ustoz.uz\nevil.uz",
        f"{'a' * 64}.uz",
        ".".join(["abcdefghij"] * 25) + ".uz",
    ],
)
async def test_what_is_not_a_name(ceo, name):
    response = await ceo.put(SETTINGS, json={"name": name})
    assert response.status_code == 422, response.text


async def test_from_the_records_to_the_address(ceo, names):
    assert (await ceo.get(SETTINGS)).json() is None
    row = await choose(ceo)
    assert (row["state"], row["problem"]) == ("waiting_dns", None)
    proof, address = row["records"]
    assert (proof["kind"], proof["host"]) == ("TXT", "_tizm.ustoz.uz")
    assert address == {"kind": "A", "host": NAME, "value": OURS}
    assert await choose(ceo) == row  # saving it again does not change the proof

    assert await check(ceo) == ("waiting_dns", "no_proof")
    names["_tizm.ustoz.uz", "TXT"] = ["something else", proof["value"]]
    assert await check(ceo) == ("waiting_dns", "no_address")
    names[NAME, "A"] = ["198.51.100.7"]
    assert await check(ceo) == ("waiting_dns", "wrong_address")
    names[NAME, "A"], names[NAME, "AAAA"] = [OURS], ["2001:db8::1"]
    assert await check(ceo) == ("waiting_dns", "wrong_address")
    assert await service.list_for_server() == []

    del names[NAME, "AAAA"]
    assert await check(ceo) == ("waiting_certificate", None)
    assert await service.list_for_server() == [(NAME, "new")]
    await service.tell_result(NAME, is_live=False)
    assert (await ceo.get(SETTINGS)).json()["problem"] == "certificate"
    assert await service.list_for_server() == [(NAME, "wait")]
    assert (await ceo.get("/centre")).json()["colour"] == "blue"

    await service.tell_result(NAME, is_live=True)
    row = (await ceo.get(SETTINGS)).json()
    assert (row["state"], row["problem"]) == ("live", None)
    assert await service.list_for_server() == [(NAME, "live")]


async def test_a_certificate_is_asked_for_again_later(ceo, names, travel):
    row = await choose(ceo)
    names["_tizm.ustoz.uz", "TXT"] = [row["records"][0]["value"]]
    names[NAME, "A"] = [OURS]
    await check(ceo)
    await service.tell_result(NAME, is_live=False)
    await check(ceo)  # pressing the button does not move it away
    travel(TODAY, (clock.at(TODAY) + timedelta(hours=18, minutes=5)).time())
    assert await service.list_for_server() == [(NAME, "new")]


async def test_silence_changes_nothing(ceo, names):
    await choose(ceo)
    names[f"_tizm.{NAME}", "silent"] = []
    assert await check(ceo) == ("waiting_dns", "silent")
    del names[f"_tizm.{NAME}", "silent"]
    await make_live(ceo, names)
    names[NAME, "silent"] = []
    assert await check(ceo) == ("live", None)


async def test_the_proof_may_be_tidied_up_but_not_the_address(ceo, names, session):
    await make_live(ceo, names)
    del names[f"_tizm.{NAME}", "TXT"]
    assert await check(ceo) == ("live", None)
    names[NAME, "A"] = ["198.51.100.7"]
    assert await check(ceo) == ("waiting_dns", "wrong_address")
    assert (await session.exec(select(Centre.domain))).all() == [None]


async def test_too_many_checks(ceo):
    assert (await ceo.post(f"{SETTINGS}/check")).status_code == 404
    await choose(ceo)
    for _ in range(service.CHECKS - 1):
        await check(ceo)
    assert (await ceo.post(f"{SETTINGS}/check")).status_code == 429


async def test_a_name_belongs_to_whoever_proves_it(ceo, names, foreign, log_in):
    await make_live(ceo, names)
    first = (await ceo.get(SETTINGS)).json()["records"][0]["value"]
    other = await log_in(foreign)
    second = (await choose(other))["records"][0]["value"]
    assert first != second
    assert await check(other) == ("waiting_dns", "no_proof")
    names[f"_tizm.{NAME}", "TXT"] = [first, second]
    assert await check(other) == ("waiting_dns", "taken")
    names[f"_tizm.{NAME}", "TXT"] = [second]
    assert await check(other) == ("waiting_certificate", None)
    row = (await ceo.get(SETTINGS)).json()
    assert (row["state"], row["problem"]) == ("waiting_dns", "no_proof")
    async with at(NAME) as guest:
        assert (await guest.get("/api/v1/brand")).json()["name"] == "foreign"


async def test_what_is_checked_by_itself(ceo, names, travel, session, foreign, log_in):
    await make_live(ceo, names)
    waiting = await choose(await log_in(foreign), "new.uz")
    names["_tizm.new.uz", "TXT"] = [waiting["records"][0]["value"]]
    names["new.uz", "A"] = [OURS]
    names[NAME, "A"] = []  # but it was looked at a moment ago

    async def states() -> dict:
        rows = await session.exec(select(CentreDomain.name, CentreDomain.state))
        return {name: state.value for name, state in rows}

    await service.check_all()
    assert await states() == {NAME: "live", "new.uz": "waiting_certificate"}
    travel(TODAY + timedelta(days=1))
    await service.check_all()
    assert (await states())[NAME] == "waiting_dns"


async def test_nobody_waits_for_ever(ceo, names, travel, session):
    row = await choose(ceo)
    names[f"_tizm.{NAME}", "TXT"] = [row["records"][0]["value"]]
    names[NAME, "A"] = [OURS]
    travel(TODAY + timedelta(days=15))
    await service.check_all()
    assert (await session.exec(select(CentreDomain.checked_at))).all() == [None]
    assert await check(ceo) == ("waiting_certificate", None)  # by the button


async def test_another_name_and_none(ceo, names, session):
    await make_live(ceo, names)
    await choose(ceo, "new.uz")
    async with at(NAME) as guest:
        assert (await guest.get("/api/v1/brand")).status_code == 400
    await make_live(ceo, names, "new.uz")
    assert (await ceo.delete(SETTINGS)).status_code == 204
    assert (await ceo.get(SETTINGS)).json() is None
    assert (await session.exec(select(Centre.domain))).all() == [None]
    async with at("new.uz") as guest:
        assert (await guest.get("/api/v1/brand")).status_code == 400


# --- what is there --------------------------------------------------------


async def test_only_known_names(ceo, names):
    await choose(ceo)
    async with at(NAME) as guest:
        assert (await guest.get("/api/v1/brand")).status_code == 400  # not proved
    await make_live(ceo, names)
    async with at("evil.uz") as guest:
        assert (await guest.get("/api/v1/health")).status_code == 400
    async with at(NAME.upper() + ":443") as guest:
        assert (await guest.get("/api/v1/brand")).json()["name"] == "own"
        for path in ("/admin", "/mcp", "/oauth/token", "/.well-known/x", "/openapi"):
            assert (await guest.get(path)).status_code == 404, path
    async with at("localhost") as guest:
        assert (await guest.get("/api/v1/brand")).json() is None
        for path in ("/", "/manifest.json", "/icon.svg", "/icon-192.png"):
            assert (await guest.get(path)).status_code == 404, path


async def test_the_list_of_names_is_not_asked_for_each_time(ceo, names, monkeypatch):
    await make_live(ceo, names)
    asked = []

    async def ask():
        asked.append(1)
        return await real()

    real = hosts._ask
    monkeypatch.setattr(hosts, "_ask", ask)
    for _ in range(5):
        await hosts.find("evil.uz")
    assert len(asked) == 1

    async def broken():
        raise OSError

    monkeypatch.setattr(hosts, "_ask", broken)
    monkeypatch.setattr(hosts, "_until", 0.0)
    assert await hosts.find(NAME)  # the old list is better than nothing


async def test_the_first_page(ceo, names, foreign, log_in):
    await make_live(ceo, names)
    async with at(NAME) as guest:
        away = await guest.get("/")
        assert (away.status_code, away.headers["location"]) == (302, "/login")
        site = (await ceo.put("/site", json=filled())).json()
        assert site["link"] == "https://ustoz.uz/"
        page = await guest.get("/")
        assert page.status_code == 200 and "noldan IELTSgacha" in page.text
        assert '<link rel="canonical" href="https://ustoz.uz/">' in page.text
        assert (await guest.get("/api/v1/brand")).json()["has_site"] is True

        # Pages of other centres stay where they are.
        other = filled(slug="boshqa")
        assert (await (await log_in(foreign)).put("/site", json=other)).is_success
        assert (await guest.get("/c/boshqa")).status_code == 404
        person = {"name": "Nodira", "phone_number": "90 555 44 33"}
        assert (await guest.post("/c/boshqa", data=person)).status_code == 404
        sent = await guest.post("/c/zukko", data=person)
        assert sent.headers["location"] == "/c/zukko?sent=1#form"
    leads = (await ceo.get("/leads?limit=5")).json()["items"]
    assert "Nodira" in {lead["name"] for lead in leads}


async def test_links_lead_to_the_own_address(ceo, names, own):
    campaign = {
        "name": "Yozgi reklama",
        "source": "instagram",
        "branch_id": own.other_branch,
    }
    made = (await ceo.post("/campaigns", json=campaign)).json()
    assert made["form_link"].startswith("https://tizm.qtest.uz/a/")
    await make_live(ceo, names)
    await ceo.put("/site", json=filled())
    found = (await ceo.get("/campaigns?limit=100")).json()["items"]
    [made] = [row for row in found if row["name"] == "Yozgi reklama"]
    code = made["form_link"].rsplit("/", 1)[1]
    assert made["form_link"] == f"https://ustoz.uz/a/{code}"
    assert made["site_link"] == f"https://ustoz.uz/?from={code}"
    for vacancy in (await ceo.get("/vacancies")).json():
        assert vacancy["link"].startswith("https://ustoz.uz/v/")


# --- sessions -------------------------------------------------------------


@pytest.fixture
async def both(own, foreign, session):
    """The HR of `own` teaches in the other centre as well."""
    hr = await session.get_one(Membership, own.staff[RoleCode.HR])
    job = Membership(user_id=hr.user_id, centre_id=foreign.centre_id, all_branches=True)
    session.add(job)
    await session.flush()
    role = await session.get_one(Role, foreign.roles[RoleCode.TEACHER])
    session.add(
        MembershipRole(
            membership_id=job.id, role_id=role.id, centre_id=foreign.centre_id
        )
    )
    await session.commit()
    return {"own": own.staff[RoleCode.HR], "foreign": str(job.id)}


async def test_a_session_there_opens_nothing_else(ceo, names, both, foreign):
    await make_live(ceo, names)
    person = {"login": "own-hr", "password": "password"}
    async with at(NAME) as browser, at("localhost") as ours:
        stranger = {"login": "foreign-ceo", "password": "password"}
        answer = await browser.post("/api/v1/auth/session", json=stranger)
        assert (answer.status_code, answer.json()["code"]) == (
            403,
            "not_of_this_centre",
        )

        assert (await browser.post("/api/v1/auth/session", json=person)).is_success
        me = (await browser.get("/api/v1/auth/me")).json()
        assert me["centre"]["name"] == "own"
        assert [row["membership_id"] for row in me["memberships"]] == [both["own"]]

        # Whoever rules over the name may have seen the session. It does not help them.
        stolen = {"Cookie": f"tizm_session={browser.cookies['tizm_session']}"}
        stolen |= {"X-CSRF-Token": me["csrf_token"]}
        body = {"membership_id": both["foreign"]}
        for client in (browser, ours):
            there = await client.put("/api/v1/auth/session", json=body, headers=stolen)
            assert there.status_code == 404
            there = await client.post("/api/v1/auth/switch", json=body, headers=stolen)
            assert there.status_code == 404
        # Nor do the sessions that follow from it.
        role = me["roles"][0]["id"]
        body = {"membership_id": both["own"], "role_id": role}
        token = (
            await ours.post("/api/v1/auth/switch", json=body, headers=stolen)
        ).json()["access_token"]
        me = await ours.get("/api/v1/auth/me", **bearer(token))
        assert len(me.json()["memberships"]) == 1

        # At our address the same person sees both.
        await ours.post("/api/v1/auth/session", json=person)
        me = (await ours.get("/api/v1/auth/me")).json()
        assert len(me["memberships"]) == 2


async def test_a_new_password_keeps_the_session_there(ceo, names, both):
    await make_live(ceo, names)
    async with at(NAME) as browser:
        browser.base_url = f"https://{NAME}/api/v1"
        person = {"login": "own-hr", "password": "password"}
        await browser.post("/auth/session", json=person)
        new = {"current": "password", "new": "another-Password-1"}
        headers = await csrf(browser)
        answer = await browser.put("/auth/password", json=new, headers=headers)
        assert answer.status_code == 204, answer.text
        assert len((await browser.get("/auth/me")).json()["memberships"]) == 1


async def test_a_session_of_the_former_owner(ceo, names, foreign, log_in):
    await make_live(ceo, names)
    async with at(NAME) as browser:
        person = {"login": "own-ceo", "password": "password"}
        await browser.post("/api/v1/auth/session", json=person)
        assert (await browser.get("/api/v1/auth/me")).is_success
        await ceo.delete(SETTINGS)
        await make_live(await log_in(foreign), names)
        assert (await browser.get("/api/v1/auth/me")).status_code == 401


# --- the look -------------------------------------------------------------


def _open(content: bytes) -> Image.Image:
    return Image.open(io.BytesIO(content)).convert("RGBA")


async def test_the_name_and_the_icons(ceo, names):
    await make_live(ceo, names)
    await ceo.patch("/centre", json={"name": "Zukko", "colour": "green"})
    assert (await ceo.get("/auth/me")).json()["centre"]["colour"] == "green"
    async with at(NAME) as guest:
        assert (await guest.get("/api/v1/brand")).json() == {
            "name": "Zukko",
            "logo_url": None,
            "colour": "green",
            "has_site": False,
        }
        manifest = await guest.get("/manifest.json")
        assert manifest.headers["content-type"] == "application/manifest+json"
        assert manifest.json()["name"] == "Zukko"
        assert manifest.json()["theme_color"] == "#1c7a4a"
        for icon in manifest.json()["icons"]:
            found = _open((await guest.get(icon["src"])).content)
            assert f"{found.width}x{found.height}" == icon["sizes"]

        letter = _open((await guest.get("/icon-512.png")).content)
        assert letter.getpixel((256, 60)) == (0x1C, 0x7A, 0x4A, 255)
        assert letter.getpixel((0, 0))[3] == 0  # the corners are cut
        assert _open((await guest.get("/icon-apple.png")).content).size == (180, 180)

        file = io.BytesIO()
        Image.new("RGB", (60, 30), "#ff0000").save(file, "PNG")
        await ceo.put("/centre/logo", files={"file": ("a.png", file.getvalue())})
        logo = _open((await guest.get("/icon-maskable.png")).content)
        assert logo.getpixel((256, 256)) == (255, 0, 0, 255)
        assert logo.getpixel((256, 130)) == (255, 255, 255, 255)
        svg = await guest.get("/icon.svg")
        assert svg.headers["content-type"] == "image/svg+xml"
        assert "data:image/png;base64," in svg.text
        assert (await guest.get("/icon-999.png")).status_code == 404


async def test_a_logo_that_is_no_picture(ceo, names):
    """Only its first bytes were looked at when it was sent."""
    await make_live(ceo, names)
    broken = b"\x89PNG\r\n\x1a\n" + b"1" * 100
    assert (await ceo.put("/centre/logo", files={"file": ("a.png", broken)})).is_success
    async with at(NAME) as guest:
        assert _open((await guest.get("/icon-192.png")).content).size == (192, 192)


async def test_who_changes_it(own, log_in):
    manager = await log_in(own, RoleCode.HR)
    for method, path in (("GET", ""), ("PUT", ""), ("DELETE", ""), ("POST", "/check")):
        body = {"name": NAME} if method == "PUT" else None
        answer = await manager.request(method, SETTINGS + path, json=body)
        assert answer.status_code == 403
    assert (await manager.patch("/centre", json={"colour": "red"})).status_code == 403
