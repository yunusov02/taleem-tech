"""Each centre has its own logo in the menu, next to its own name."""

import pytest

from apps.types import RoleCode

PNG = b"\x89PNG\r\n\x1a\n" + b"1" * 100
JPEG = b"\xff\xd8\xff\xe0" + b"2" * 100


async def upload(client, content: bytes, name="logo.png"):
    return await client.put("/centre/logo", files={"file": (name, content)})


async def logo_of(client) -> str | None:
    return (await client.get("/auth/me")).json()["centre"]["logo_url"]


async def get(anonymous, url: str):
    return await anonymous.get(url.removeprefix("/api/v1"))


async def test_logo_is_uploaded_replaced_and_removed(ceo, anonymous):
    assert await logo_of(ceo) is None
    response = await upload(ceo, PNG)
    assert response.status_code == 200, response.text
    first = await logo_of(ceo)
    assert first == response.json()["logo_url"]

    picture = await get(anonymous, first)  # an <img> has no token
    assert (picture.status_code, picture.content) == (200, PNG)
    assert picture.headers["content-type"] == "image/png"
    assert picture.headers["x-content-type-options"] == "nosniff"

    await upload(ceo, JPEG)
    second = await logo_of(ceo)
    assert second != first
    assert (await get(anonymous, first)).status_code == 404
    assert (await get(anonymous, second)).headers["content-type"] == "image/jpeg"

    assert (await ceo.delete("/centre/logo")).status_code == 200
    assert await logo_of(ceo) is None
    assert (await get(anonymous, second)).status_code == 404


async def test_centres_do_not_share_a_logo(ceo, own, foreign, log_in):
    other = await log_in(foreign)
    await upload(ceo, PNG)
    assert await logo_of(other) is None
    await upload(other, JPEG)
    assert (await ceo.delete("/centre/logo")).status_code == 200
    assert await logo_of(other) is not None


@pytest.mark.parametrize(
    "content, code",
    [
        (b"<svg xmlns='http://www.w3.org/2000/svg' onload='x()'/>", "not_a_picture"),
        (b"", "not_a_picture"),
        (PNG + b"0" * 300 * 1024, "file_too_large"),
    ],
)
async def test_what_is_not_a_logo(ceo, content, code):
    response = await upload(ceo, content)
    assert (response.status_code, response.json()["code"]) == (400, code)
    assert await logo_of(ceo) is None


async def test_only_the_settings_permission_changes_it(own, log_in):
    teacher = await log_in(own, RoleCode.TEACHER)
    assert (await upload(teacher, PNG)).status_code == 403
    assert (await teacher.delete("/centre/logo")).status_code == 403


async def test_audit_log_has_no_bytes(ceo):
    await upload(ceo, PNG)
    log = await ceo.get("/audit-log?entity=centre_logo")
    assert log.status_code == 200 and "***" in log.text and "1111" not in log.text
