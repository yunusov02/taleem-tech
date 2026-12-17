"""Printed papers: the contract, the receipt and the pay sheet."""

from datetime import timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from fontTools.ttLib import TTFont
from pypdf import PdfReader

from apps.documents.paper import FONTS, money
from apps.documents.words import _MONTHS, _VALUES, _WORDS
from apps.types import RoleCode
from tests.conftest import TODAY
from tests.test_money import Office


async def words_of(client, path: str, body=None) -> str:
    """What a person reads on the paper, with single spaces."""
    response = await client.request("POST" if body else "GET", path, json=body)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith("inline")
    pages = PdfReader(BytesIO(response.content)).pages
    return " ".join(" ".join(page.extract_text() for page in pages).split())


@pytest.fixture
def office(ceo, own) -> Office:
    return Office(ceo, own)


async def make(office: Office) -> dict:
    return await office.call("POST", f"/contracts/{office.world.ids['enrollment_id']}")


def test_the_fonts_have_every_sign_that_is_printed():
    """What they do not have is left out without a word: −5 became 5."""
    words = [word for pair in (*_WORDS.values(), *_VALUES.values()) for word in pair]
    months = [month for names in _MONTHS.values() for month in names]
    printed = set("".join([*words, *months, money(Decimal(-1_234_567))]))
    for font in FONTS.glob("*.ttf"):
        assert printed <= {chr(code) for code in TTFont(font).getBestCmap()}, font.name


async def test_a_debt_has_a_minus_on_the_receipt(office, ceo):
    await office.teach([TODAY - timedelta(days=2), TODAY])
    payment = await office.pay(1_000)
    words = await words_of(ceo, f"/payments/{payment['id']}/receipt")
    assert "–91 308 so'm" in words


# --- the contract ---------------------------------------------------------


async def test_contract_is_filled_in_and_numbered(office, ceo):
    first, second = await make(office), await make(office)
    assert second["number"] == first["number"] + 1
    words = await words_of(ceo, f"/contracts/{first['id']}/file")
    assert f"№ {first['number']}" in words
    assert "Valijon" in words and "+998907778899" in words  # the parent signs
    assert "600 000 so'm oyiga" in words
    assert "{" not in words
    listed = await office.call("GET", f"/contracts?student_id={office.student}")
    assert [row["number"] for row in listed][:2] == [second["number"], first["number"]]


async def test_signed_contract_does_not_change(office, ceo):
    old = await make(office)
    before = await words_of(ceo, f"/contracts/{old['id']}/file")
    text = "# Yangi shartnoma {number}\n\n{student} va {guardian}"
    await office.call("PUT", "/contract-template", {"text": text})
    await office.call("PATCH", f"/students/{office.student}", {"first_name": "Boshqa"})
    assert await words_of(ceo, f"/contracts/{old['id']}/file") == before
    new = await make(office)
    words = await words_of(ceo, f"/contracts/{new['id']}/file")
    assert "Yangi shartnoma" in words and "Boshqa" in words


async def test_number_of_a_deleted_contract_is_not_used_again(office):
    contract = await make(office)
    await office.call("DELETE", f"/contracts/{contract['id']}")
    await office.call("GET", f"/contracts/{contract['id']}/file", expected=404)
    assert (await make(office))["number"] == contract["number"] + 1


async def test_template_with_an_unknown_word(office, ceo):
    text = "Shartnoma {number} {parol} {student}"
    for method, path in (
        ("PUT", "/contract-template"),
        ("POST", "/contract-template/preview"),
    ):
        answer = await office.call(method, path, {"text": text}, expected=400)
        assert answer["code"] == "message_unknown_words"
        assert "{parol}" in answer["message"]
    words = await words_of(
        ceo, "/contract-template/preview", {"text": "Namuna: {student}, {price}"}
    )
    assert "Namuna: Ali Valiyev, 600 000 so'm oyiga" in words


async def test_what_is_not_known_is_left_for_a_pen(office, ceo):
    text = "Manzil: {address} va telefon: {student_phone}"
    await office.call("PATCH", f"/students/{office.student}", {"address": None})
    await office.call("PUT", "/contract-template", {"text": text})
    contract = await make(office)
    assert "Manzil: ____" in await words_of(ceo, f"/contracts/{contract['id']}/file")


async def test_contracts_are_not_for_teachers(own, log_in):
    teacher = await log_in(own, RoleCode.TEACHER)
    path = f"/contracts?student_id={own.ids['student_id']}"
    assert (await teacher.get(path)).status_code == 403
    path = f"/contracts/{own.ids['contract_id']}/file"
    assert (await teacher.get(path)).status_code == 403
    assert (await teacher.get("/contract-template")).status_code == 403


# --- the receipt ----------------------------------------------------------


async def test_receipt(office, ceo):
    payment = await office.pay(250_000)
    path = f"/payments/{payment['id']}/receipt"
    words = await words_of(ceo, path)
    balance = f"{int(await office.balance()):,}".replace(",", " ").replace("-", "–")
    for part in ("To'lov cheki", "250 000 so'm", "Naqd", f"{balance} so'm"):
        assert part in words
    assert "Fiskal chek emas" in words and "BEKOR" not in words
    assert "Квитанция об оплате" in await words_of(ceo, path + "?language=ru")

    await office.call("POST", f"/payments/{payment['id']}/cancel", {"reason": "Xato"})
    assert "BEKOR QILINGAN" in await words_of(ceo, path)


async def test_receipt_of_a_refund(office, ceo):
    await office.pay(300_000)
    body = {"student_id": office.student, "amount": "50000", "method": "cash"}
    refund = await office.call("POST", "/payments/refund", {**body, "comment": "Ketdi"})
    words = await words_of(ceo, f"/payments/{refund['id']}/receipt")
    assert "Pul qaytarish cheki" in words and "50 000 so'm" in words


# --- the pay sheet --------------------------------------------------------


async def test_pay_sheet_has_the_same_total(office, ceo):
    rows = (await office.call("GET", "/payrolls?period=2026-12-01"))["items"]
    total = sum(Decimal(row["total"]) for row in rows)
    words = await words_of(ceo, "/payrolls/sheet?period=2026-12-15")
    assert "Ish haqi vedomosti: dekabr 2026" in words
    assert f"{int(total):,}".replace(",", " ") in words
    for row in rows:
        assert row["staff"]["name"] in words


async def test_pay_sheet_of_an_empty_month(ceo):
    words = await words_of(ceo, "/payrolls/sheet?period=2020-01-01&language=ru")
    assert "январь 2020" in words
