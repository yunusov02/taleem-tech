"""The public page of a centre: who builds it, what it shows and where forms go."""

from datetime import timedelta

import pytest
from sqlmodel import select

from apps import clock
from apps.site import page
from apps.site.models import SitePicture
from apps.site.service import suggest_slug
from apps.types import RoleCode, SiteBlockKind
from tests.test_logo import PNG
from tests.test_money import Office

PUBLIC = "http://localhost/c"
PERSON = {"name": "Nodira", "phone_number": "90 555 44 33"}


@pytest.fixture
async def office(ceo, own) -> Office:
    return Office(ceo, own)


def filled(**changes) -> dict:
    """A page with something in every block."""
    items = [{"title": "Aziza opa", "text": "IELTS 8.0"}]
    blocks = [
        {"kind": kind, "text": f"Matn {kind.value}", "items": items}
        for kind in SiteBlockKind
    ]
    return {
        "slug": "zukko",
        "is_published": True,
        "language": "uz",
        "colour": "green",
        "headline": "Ingliz tili noldan IELTSgacha",
        "intro": "Chilonzorda, 2018-yildan beri",
        "blocks": blocks,
        **changes,
    }


async def read(anonymous, path: str = "zukko", expected: int = 200) -> str:
    response = await anonymous.get(f"{PUBLIC}/{path}")
    assert response.status_code == expected
    return response.text


# --- the editor -----------------------------------------------------------


def test_addresses_from_names():
    assert suggest_slug("O'quv Markaz № 1") == "oquv-markaz-1"
    assert suggest_slug("Zukko Академия") == "zukko-akademiya"
    assert suggest_slug("Ўқиш маркази") == "oqish-markazi"
    assert suggest_slug("21 asr") == "asr"
    assert suggest_slug("№ 5") == "markaz"


async def test_the_first_page_is_only_a_suggestion(office, anonymous):
    site = await office.call("GET", "/site")
    assert not site["is_published"] and len(site["blocks"]) == len(SiteBlockKind)
    shown = [block["kind"] for block in site["blocks"] if block["is_shown"]]
    assert shown == ["courses", "branches", "form"]
    await read(anonymous, site["slug"], expected=404)

    site.pop("link")
    saved = await office.call("PUT", "/site", {**site, "is_published": True})
    assert saved["link"] == f"https://tizm.qtest.uz/c/{site['slug']}"
    assert "English" in await read(anonymous, site["slug"])


async def test_the_page_shows_what_was_written(office, anonymous):
    await office.call("PUT", "/site", filled(telegram="https://t.me/zukko_uz"))
    html = await read(anonymous)
    for text in ("Ingliz tili noldan IELTSgacha", "Aziza opa", "Matn reviews"):
        assert text in html
    assert 'href="https://t.me/zukko_uz"' in html
    assert "600 000 so&#39;m, oyiga" in html
    assert "#1c7a4a" in html

    blocks = filled()["blocks"]
    for block in blocks:
        block["is_shown"] = block["kind"] == "reviews"
    body = filled(blocks=blocks, shows_prices=False, language="ru")
    await office.call("PUT", "/site", body)
    html = await read(anonymous)
    assert "Отзывы" in html and "Matn reviews" in html
    assert "Matn courses" not in html and "<form" not in html

    await office.call("PUT", "/site", filled(is_published=False))
    assert "Bunday sahifa yo&#39;q" in await read(anonymous, expected=404)


async def test_nothing_that_is_typed_becomes_code(office, anonymous):
    evil = '"><script>alert(1)</script>'
    items = [{"title": evil, "text": evil}]
    blocks = [
        {"kind": kind, "title": evil, "text": evil, "items": items}
        for kind in SiteBlockKind
    ]
    body = filled(headline=evil, intro=evil, blocks=blocks)
    await office.call("PUT", "/site", body)
    response = await anonymous.get(f"{PUBLIC}/zukko", params={"from": evil})
    assert "<script" not in response.text
    policy = response.headers["content-security-policy"]
    assert "default-src 'none'" in policy and "script" not in policy
    for wrong in ("javascript:alert(1)", "https://evil.uz/x y", "a b c d e"):
        await office.call("PUT", "/site", filled(telegram=wrong), expected=422)


async def test_wrong_pages(office):
    blocks = filled()["blocks"]
    for wrong in (
        {"slug": "Zukko"},
        {"slug": "-a"},
        {"headline": ""},
        {"blocks": blocks[:-1]},
        {"blocks": [*blocks[:-1], blocks[0]]},
    ):
        await office.call("PUT", "/site", filled(**wrong), expected=422)


async def test_an_address_belongs_to_one_centre(office, log_in, foreign):
    await office.call("PUT", "/site", filled())
    other = await log_in(foreign, RoleCode.CEO)
    response = await other.put("/site", json=filled())
    assert (response.status_code, response.json()["code"]) == (
        409,
        "site_address_taken",
    )
    assert (await other.get("/site")).json()["headline"] != filled()["headline"]
    assert (await other.put("/site", json=filled(slug="boshqa"))).status_code == 200


async def test_preview_stores_nothing(office, ceo, anonymous):
    response = await ceo.post("/site/preview", json=filled())
    assert response.status_code == 200
    assert "Ingliz tili noldan IELTSgacha" in response.text
    await read(anonymous, expected=404)
    assert (await office.call("GET", "/site"))["slug"] != "zukko"


async def test_who_builds_it(own, log_in):
    for role, expected in (
        (RoleCode.MARKETING, 200),
        (RoleCode.MANAGER, 200),
        (RoleCode.ADMIN, 403),
        (RoleCode.TEACHER, 403),
    ):
        client = await log_in(own, role)
        assert (await client.get("/site")).status_code == expected


# --- pictures -------------------------------------------------------------


async def test_pictures(office, ceo, anonymous, session, foreign, log_in):
    async def add(client=ceo, content=PNG):
        return await client.post("/site/pictures", files={"file": ("a.png", content)})

    assert (await add(content=b"<svg/>")).status_code == 400
    cover, forgotten = [(await add()).json()["id"] for _ in range(2)]
    body = filled(cover_id=cover)
    body["blocks"][3]["items"][0]["picture_id"] = cover
    await office.call("PUT", "/site", body)
    assert f"/api/v1/site-pictures/{cover}" in await read(anonymous)
    assert (await anonymous.get(f"/site-pictures/{cover}")).content == PNG

    theirs = (await add(await log_in(foreign, RoleCode.CEO))).json()["id"]
    await office.call("PUT", "/site", filled(cover_id=theirs), expected=404)

    # One that nobody has used disappears the day after.
    for picture in (await session.exec(select(SitePicture))).all():
        picture.created_at = clock.now() - timedelta(days=2)
    await session.commit()
    await office.call("PUT", "/site", body)
    assert (await anonymous.get(f"/site-pictures/{cover}")).status_code == 200
    assert (await anonymous.get(f"/site-pictures/{forgotten}")).status_code == 404
    assert (await anonymous.get(f"/site-pictures/{theirs}")).status_code == 200


async def test_fonts(anonymous):
    font = await anonymous.get(f"{PUBLIC}/-/archivo.woff2")
    assert font.headers["content-type"] == "font/woff2"
    for wrong in ("../page.py", "%2e%2e%2fpage.py", "page.py"):
        assert (await anonymous.get(f"{PUBLIC}/-/{wrong}")).status_code == 404


# --- the form -------------------------------------------------------------


async def test_an_application_becomes_a_lead(office, own, anonymous):
    await office.call("PUT", "/site", filled())
    form = {
        **PERSON,
        "course_id": own.ids["course_id"],
        "branch_id": own.other_branch,
    }
    response = await anonymous.post(f"{PUBLIC}/zukko", data=form)
    assert response.status_code == 303
    assert response.headers["location"] == "/c/zukko?sent=1#form"
    assert "Arizangiz qabul qilindi" in await read(anonymous, "zukko?sent=1")
    (lead,) = (await office.call("GET", "/leads?q=5554433"))["items"]
    assert (lead["name"], lead["source"]) == ("Nodira", "website")
    assert lead["branch"]["name"] == "Second"
    assert lead["course"]["id"] == own.ids["course_id"]


async def test_mistakes_are_explained_next_to_the_field(office, anonymous):
    await office.call("PUT", "/site", filled())
    form = {"name": "N", "phone_number": "12345", "from": "x"}
    response = await anonymous.post(f"{PUBLIC}/zukko", data=form)
    assert response.status_code == 422
    assert "kamida ikki harf" in response.text and "Raqamni tekshiring" in response.text
    assert 'value="12345"' in response.text  # nothing has to be typed again
    assert (await office.call("GET", "/leads?q=12345"))["total"] == 0


async def test_robots_and_crowds(office, anonymous, monkeypatch):
    await office.call("PUT", "/site", filled())
    robot = await anonymous.post(f"{PUBLIC}/zukko", data={**PERSON, "website": "x"})
    assert robot.status_code == 303
    assert (await office.call("GET", "/leads?q=5554433"))["total"] == 0

    monkeypatch.setattr("apps.site.routes.PER_HOUR_IN_CAMPAIGN", 1)
    response = await anonymous.post(f"{PUBLIC}/zukko", data=PERSON)
    assert response.status_code == 429 and "Bir soatdan keyin" in response.text
    assert (await anonymous.post(f"{PUBLIC}/boshqa", data=PERSON)).status_code == 404


async def test_the_campaign_is_remembered(office, own, foreign, anonymous, log_in):
    async def campaign(client=office.client) -> dict:
        return (await client.get("/campaigns")).json()["items"][0]

    assert (await campaign())["site_link"] is None
    await office.call("PUT", "/site", filled())
    link = (await campaign())["site_link"]
    code = link.split("?from=")[1]
    assert f'name="came_from" value="{code}"' in await read(
        anonymous, f"zukko?from={code}"
    )
    await anonymous.post(f"{PUBLIC}/zukko", data={**PERSON, "came_from": code})
    (lead,) = (await office.call("GET", "/leads?q=5554433"))["items"]
    assert lead["campaign"]["id"] == own.ids["campaign_id"]

    # The mark of another centre says nothing here.
    other = await log_in(foreign, RoleCode.CEO)
    code = (await campaign(other))["form_link"].split("/")[-1]
    other_person = {"name": "Olim", "phone_number": "90 777 66 55", "came_from": code}
    await anonymous.post(f"{PUBLIC}/zukko", data=other_person)
    (lead,) = (await office.call("GET", "/leads?q=7776655"))["items"]
    assert lead["campaign"] is None


def test_every_colour_is_dark_enough_for_white_letters():
    def light(value: str) -> float:
        part = int(value, 16) / 255
        return part / 12.92 if part <= 0.03928 else ((part + 0.055) / 1.055) ** 2.4

    for colour in page.COLOURS.values():
        red, green, blue = (light(colour[i : i + 2]) for i in (1, 3, 5))
        shade = 0.2126 * red + 0.7152 * green + 0.0722 * blue
        assert 1.05 / (shade + 0.05) >= 4.5, colour
