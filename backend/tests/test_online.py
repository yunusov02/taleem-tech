"""Payme, Click and Uzum tell us about payments. Each is written down exactly once."""

import asyncio
import hashlib
from base64 import b64decode, b64encode
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from itertools import count

import pytest
from openpyxl import Workbook

from apps import clock
from apps.online.click import sign
from apps.online.gateway import to_ms
from apps.worker import close_all
from tests.conftest import TODAY, new_client
from tests.test_money import Office

KEY = "very-secret-key"
SUM = 600_000


def basic(login: str, password: str) -> dict[str, str]:
    words = b64encode(f"{login}:{password}".encode()).decode()
    return {"Authorization": f"Basic {words}"}


def now_ms() -> int:
    return to_ms(clock.now())


class Books(Office):
    """Also checks that a payment is in the cash book and not only on the balance."""

    async def connect(self, kind: str, **fields) -> dict:
        fields = {"kind": kind, "secret": KEY, **fields}
        return await self.call("POST", "/payment-providers", fields)

    async def code(self, student=None) -> str:
        path = f"/students/{student or self.student}"
        return (await self.call("GET", path))["code"]

    async def in_cash_book(self, method: str) -> list[Decimal]:
        page = await self.call("GET", f"/cash-entries?method={method}&limit=100")
        return sorted(Decimal(row["amount"]) for row in page["items"])


@pytest.fixture
async def office(ceo, own) -> Books:
    return Books(ceo, own)


# --- Payme ----------------------------------------------------------------


class Payme:
    def __init__(self, client, provider: dict, code: str):
        self.client, self.code = client, code
        self.path = provider["callback_url"].split("/api/v1")[1]
        self.headers = basic("Paycom", KEY)

    async def call(self, method: str, **params) -> dict:
        body = {"jsonrpc": "2.0", "id": 5, "method": method, "params": params}
        response = await self.client.post(self.path, json=body, headers=self.headers)
        assert response.status_code == 200, response.text
        answer = response.json()
        assert answer["id"] == 5
        return answer

    async def ok(self, method: str, **params) -> dict:
        answer = await self.call(method, **params)
        assert "error" not in answer, answer
        return answer["result"]

    async def error(self, method: str, **params) -> int:
        error = (await self.call(method, **params))["error"]
        assert set(error["message"]) == {"uz", "ru", "en"}
        return error["code"]

    def order(self, amount=SUM, **account) -> dict:
        return {
            "amount": int(Decimal(str(amount)) * 100),
            "account": {"student": self.code, **account},
        }

    async def create(self, name="t1", at=None, **order) -> dict:
        order = self.order(**order)
        at = now_ms() if at is None else at
        return await self.ok("CreateTransaction", id=name, time=at, **order)


@pytest.fixture
async def payme(office, anonymous) -> Payme:
    provider = await office.connect("payme", merchant_id="5e730e8e0b852a417aa49ceb")
    return Payme(anonymous, provider, await office.code())


async def test_payme_payment(office, payme):
    allowed = await payme.ok("CheckPerformTransaction", **payme.order())
    assert allowed == {"allow": True, "additional": {"name": "Ali V."}}

    created = await payme.create()
    assert created["state"] == 1 and created["create_time"] > 0
    assert await office.balance() == 0

    performed = await payme.ok("PerformTransaction", id="t1")
    assert performed["state"] == 2
    assert performed["transaction"] == created["transaction"]
    assert await office.balance() == SUM
    assert await office.in_cash_book("payme") == [SUM]

    status = await payme.ok("CheckTransaction", id="t1")
    assert status == {
        "create_time": created["create_time"],
        "perform_time": performed["perform_time"],
        "cancel_time": 0,
        "transaction": created["transaction"],
        "state": 2,
        "reason": None,
    }


async def test_payme_repeats_requests(office, payme):
    """Their network failed, so they ask again and must hear the same."""
    at = now_ms()
    assert await payme.create(at=at) == await payme.create(at=at)
    first = await payme.ok("PerformTransaction", id="t1")
    assert await payme.ok("PerformTransaction", id="t1") == first
    assert await office.balance() == SUM
    first = await payme.ok("CancelTransaction", id="t1", reason=5)
    assert await payme.ok("CancelTransaction", id="t1", reason=5) == first
    assert await office.balance() == 0


async def test_payme_asks_twice_at_the_same_moment(office, payme):
    at = now_ms()
    created = await asyncio.gather(*(payme.create(at=at) for _ in range(4)))
    assert len({answer["transaction"] for answer in created}) == 1
    performed = await asyncio.gather(
        *(payme.ok("PerformTransaction", id="t1") for _ in range(4))
    )
    assert len({answer["perform_time"] for answer in performed}) == 1
    assert await office.balance() == SUM
    assert await office.in_cash_book("payme") == [SUM]


async def test_payme_cancels_before_and_after_paying(office, payme):
    await payme.create("before")
    cancelled = await payme.ok("CancelTransaction", id="before", reason=3)
    assert cancelled["state"] == -1 and cancelled["cancel_time"] > 0
    assert await payme.error("PerformTransaction", id="before") == -31008
    assert await office.in_cash_book("payme") == []

    await payme.create("after")
    await payme.ok("PerformTransaction", id="after")
    cancelled = await payme.ok("CancelTransaction", id="after", reason=5)
    assert cancelled["state"] == -2
    assert await office.balance() == 0
    assert await office.in_cash_book("payme") == [-SUM, SUM]
    status = await payme.ok("CheckTransaction", id="after")
    assert (status["state"], status["reason"]) == (-2, 5)


async def test_payme_takes_money_back_after_the_lessons(office, payme):
    """The bank has already decided, so the student is in debt again."""
    await payme.create()
    await payme.ok("PerformTransaction", id="t1")
    await office.teach([TODAY])
    charged = await office.balance() - SUM
    assert charged < 0
    await payme.ok("CancelTransaction", id="t1", reason=5)
    assert await office.balance() == charged


async def test_payme_payment_that_waited_too_long(office, payme, travel):
    await payme.create()
    travel(TODAY + timedelta(days=1))
    assert await payme.error("PerformTransaction", id="t1") == -31008
    status = await payme.ok("CheckTransaction", id="t1")
    assert (status["state"], status["reason"]) == (-1, 4)
    assert await office.in_cash_book("payme") == []


async def test_payme_errors(payme):
    check = "CheckPerformTransaction"
    assert await payme.error(check, **payme.order(student="XXX000000")) == -31050
    assert await payme.error(check, **payme.order(amount=10)) == -31001
    assert await payme.error(check, amount="100", account={}) == -31001
    assert await payme.error(check, account={"student": "A"}) == -32600
    assert await payme.error(check, amount=100_000_00, account=[]) == -32600
    assert await payme.error("PerformTransaction", id="unknown") == -31003
    assert await payme.error("CheckTransaction") == -32600
    assert await payme.error("Hello") == -32601
    body = (await payme.client.post(payme.path, headers=payme.headers)).json()
    assert body["error"]["code"] == -32700

    payme.headers = basic("Paycom", "wrong")
    assert await payme.error(check, **payme.order()) == -32504
    payme.headers = {}
    assert await payme.error(check, **payme.order()) == -32504


async def test_code_is_typed_by_hand(payme):
    payme.code = f" {payme.code[:3].lower()} {payme.code[3:]} "
    assert (await payme.ok("CheckPerformTransaction", **payme.order()))["allow"]


async def test_payme_statement(payme):
    start = now_ms()
    for index in range(3):
        await payme.create(f"t{index}", at=start + index)
    await payme.ok("PerformTransaction", id="t1")
    query = {"from": start + 1, "to": start + 2}
    rows = (await payme.ok("GetStatement", **query))["transactions"]
    assert [(row["id"], row["state"]) for row in rows] == [("t1", 2), ("t2", 1)]
    assert rows[0]["time"] == start + 1
    assert rows[0]["amount"] == SUM * 100
    assert rows[0]["account"] == {"student": payme.code}


async def test_fiscal_receipt(office, payme):
    provider = (await office.call("GET", "/payment-providers"))[0]
    path = f"/payment-providers/{provider['id']}"
    await office.call("PATCH", path, {"ikpu": "1" * 17}, expected=400)
    details = {"ikpu": "1" * 17, "package_code": "1234", "vat_percent": 12}
    await office.call("PATCH", path, details)
    allowed = await payme.ok("CheckPerformTransaction", **payme.order())
    assert allowed["detail"]["receipt_type"] == 0
    [item] = allowed["detail"]["items"]
    assert item["price"] * item["count"] == SUM * 100
    assert (item["code"], item["vat_percent"]) == ("1" * 17, 12)

    await payme.create()
    await payme.ok("PerformTransaction", id="t1")
    fiscal = {"receipt_id": 1, "qr_code_url": "https://ofd.soliq.uz/check?t=1"}
    saved = await payme.ok("SetFiscalData", id="t1", type="PERFORM", fiscal_data=fiscal)
    assert saved == {"success": True}
    unknown = {"id": "no", "type": "PERFORM", "fiscal_data": fiscal}
    assert await payme.error("SetFiscalData", **unknown) == -31003
    page = await office.call("GET", "/online-payments?state=paid")
    assert page["items"][0]["receipt_url"] == fiscal["qr_code_url"]

    # It becomes a link on our page, so only a web address is let through.
    fiscal["qr_code_url"] = "javascript:alert(1)"
    await payme.ok("SetFiscalData", id="t1", type="PERFORM", fiscal_data=fiscal)
    page = await office.call("GET", "/online-payments?state=paid")
    assert page["items"][0]["receipt_url"] is None


# --- Click ----------------------------------------------------------------


class Click:
    def __init__(self, client, provider: dict, code: str):
        self.client, self.code = client, code
        self.path = provider["callback_url"].split("/api/v1")[1]

    async def call(self, action: int, secret=KEY, **fields) -> dict:
        form = {
            "click_trans_id": "1001",
            "service_id": "77",
            "click_paydoc_id": "5",
            "merchant_trans_id": self.code,
            "amount": f"{SUM}.00",
            "action": str(action),
            "error": "0",
            "error_note": "Success",
            "sign_time": "2026-12-16 12:00:00",
            **{key: str(value) for key, value in fields.items()},
        }
        form.setdefault("sign_string", sign(form, secret))
        response = await self.client.post(self.path, data=form)
        assert response.status_code == 200, response.text
        return response.json()

    async def complete(self, prepared: dict, **fields) -> dict:
        number = prepared["merchant_prepare_id"]
        return await self.call(1, merchant_prepare_id=number, **fields)


@pytest.fixture
async def click(office, anonymous) -> Click:
    provider = await office.connect("click", merchant_id="12", service_id="77")
    return Click(anonymous, provider, await office.code())


def test_click_signature():
    """The formula of their documentation, written out."""
    form = {
        "click_trans_id": "1",
        "service_id": "2",
        "merchant_trans_id": "ABC",
        "merchant_prepare_id": "9",
        "amount": "1000",
        "action": "1",
        "sign_time": "2026-12-16 12:00:00",
    }
    words = "12" + KEY + "ABC" + "9" + "1000" + "1" + "2026-12-16 12:00:00"
    assert sign(form, KEY) == hashlib.md5(words.encode()).hexdigest()
    words = "12" + KEY + "ABC" + "1000" + "0" + "2026-12-16 12:00:00"
    form["action"] = "0"
    assert sign(form, KEY) == hashlib.md5(words.encode()).hexdigest()


async def test_click_payment(office, click):
    prepared = await click.call(0)
    assert prepared["error"] == 0
    assert prepared["click_trans_id"] == 1001
    assert prepared["merchant_trans_id"] == click.code
    assert (await click.call(0))["merchant_prepare_id"] == (
        prepared["merchant_prepare_id"]
    )
    assert await office.balance() == 0

    completed = await click.complete(prepared)
    assert completed["error"] == 0 and completed["merchant_confirm_id"]
    assert (await click.complete(prepared))["error"] == -4
    assert (await click.call(0))["error"] == -4
    assert await office.balance() == SUM
    assert await office.in_cash_book("click") == [SUM]


async def test_click_card_refused(office, click):
    prepared = await click.call(0)
    assert (await click.complete(prepared, error=-5017))["error"] == -9
    assert (await click.complete(prepared))["error"] == -9
    assert await office.in_cash_book("click") == []


async def test_click_late_refusal_changes_nothing(office, click):
    prepared = await click.call(0)
    await click.complete(prepared)
    assert (await click.complete(prepared, error=-5017))["error"] == -4
    assert await office.balance() == SUM


async def test_click_errors(office, click):
    assert (await click.call(0, secret="wrong"))["error"] == -1
    assert (await click.call(0, sign_string="é"))["error"] == -1
    assert (await click.call(0, merchant_trans_id="XXX"))["error"] == -5
    assert (await click.call(0, amount="5"))["error"] == -2
    assert (await click.call(0, amount="NaN"))["error"] == -2
    assert (await click.call(2))["error"] == -3
    assert (await click.call(0, service_id="78"))["error"] == -8
    assert (await click.call(1))["error"] == -8
    assert (await click.call(1, merchant_prepare_id=1))["error"] == -6
    prepared = await click.call(0)
    assert (await click.complete(prepared, amount="1000.00"))["error"] == -2
    assert (await click.call(1, merchant_prepare_id=999))["error"] == -6
    assert await office.balance() == 0


# --- Uzum -----------------------------------------------------------------


class Uzum:
    def __init__(self, client, provider: dict, code: str):
        self.client, self.code = client, code
        self.path = provider["callback_url"].split("/api/v1")[1]
        self.headers = basic("uzum", KEY)
        self.names = count()

    async def call(self, action: str, expected=200, **fields) -> dict:
        body = {"serviceId": 498, "timestamp": now_ms(), **fields}
        if action in ("check", "create"):
            body.setdefault("params", {"account": self.code})
        response = await self.client.post(
            f"{self.path}/{action}", json=body, headers=self.headers
        )
        assert response.status_code == expected, response.text
        return response.json()

    async def error(self, action: str, **fields) -> str:
        answer = await self.call(action, 400, **fields)
        assert answer["status"] == "FAILED"
        return answer["errorCode"]


@pytest.fixture
async def uzum(office, own, anonymous) -> Uzum:
    path = f"/payment-providers/{own.ids['provider_id']}"
    fields = {"secret": KEY, "service_id": "498"}
    provider = await office.call("PATCH", path, fields)
    return Uzum(anonymous, provider, await office.code())


async def test_uzum_payment(office, uzum):
    checked = await uzum.call("check")
    assert checked["status"] == "OK" and checked["serviceId"] == 498
    assert checked["data"]["fio"] == {"value": "Ali V."}

    created = await uzum.call("create", transId="u1", amount=SUM * 100)
    assert created["status"] == "CREATED" and created["transId"] == "u1"
    assert created["amount"] == SUM * 100 and created["transTime"]
    again = {"transId": "u1", "amount": SUM * 100}
    assert await uzum.error("create", **again) == "10010"
    status = await uzum.call("status", transId="u1")
    assert status["confirmTime"] is None and status["reverseTime"] is None

    confirmed = await uzum.call("confirm", transId="u1", paymentSource="UZCARD")
    assert confirmed["status"] == "CONFIRMED" and confirmed["confirmTime"]
    assert await uzum.error("confirm", transId="u1") == "10016"
    assert await office.balance() == SUM
    assert await office.in_cash_book("uzum") == [SUM]

    reversed_ = await uzum.call("reverse", transId="u1")
    assert reversed_["status"] == "REVERSED" and reversed_["reverseTime"]
    assert await uzum.error("reverse", transId="u1") == "10018"
    assert await office.balance() == 0
    assert await office.in_cash_book("uzum") == [-SUM, SUM]


async def test_uzum_unconfirmed_payment_expires(office, uzum, travel):
    await uzum.call("create", transId="u1", amount=SUM * 100)
    travel(TODAY + timedelta(days=1))
    assert await uzum.error("confirm", transId="u1") == "10015"
    assert (await uzum.call("status", transId="u1"))["status"] == "REVERSED"
    assert await office.balance() == 0


async def test_uzum_errors(uzum):
    assert await uzum.error("check", params={"account": "X"}) == "10007"
    assert await uzum.error("check", params={}) == "10005"
    assert await uzum.error("check", params=None) == "10005"
    assert await uzum.error("check", serviceId=1) == "10006"
    assert await uzum.error("create", transId="u", amount=1) == "10011"
    assert await uzum.error("create", amount=SUM * 100) == "10005"
    assert await uzum.error("confirm", transId="unknown") == "10014"
    path = f"{uzum.path}/check"
    broken = await uzum.client.post(path, content=b"{", headers=uzum.headers)
    assert broken.json()["errorCode"] == "10002"
    uzum.headers = basic("uzum", "wrong")
    assert await uzum.error("check") == "10001"


# --- the centre -----------------------------------------------------------


async def test_secret_is_never_shown(office, payme):
    listed = await office.client.get("/payment-providers")
    assert KEY not in listed.text
    log = await office.client.get("/audit-log?entity=payment_provider")
    assert "payment_provider" in log.text and KEY not in log.text


async def test_contract_must_be_complete(office):
    for kind, fields in (
        ("payme", {}),
        ("click", {"merchant_id": "1"}),
    ):
        body = {"kind": kind, "secret": KEY, **fields}
        answer = await office.call("POST", "/payment-providers", body, expected=400)
        assert answer["code"] == "provider_incomplete"
    await office.connect("payme", merchant_id="1")
    body = {"kind": "payme", "secret": KEY, "merchant_id": "2"}
    await office.call("POST", "/payment-providers", body, expected=409)


async def test_closed_contract_finishes_what_was_begun(office, payme):
    await payme.create()
    [provider] = [
        row
        for row in await office.call("GET", "/payment-providers")
        if row["kind"] == "payme"
    ]
    path = f"/payment-providers/{provider['id']}"
    await office.call("PATCH", path, {"is_active": False})
    order = payme.order()
    assert await payme.error("CheckPerformTransaction", **order) == -31051
    await payme.ok("PerformTransaction", id="t1")
    assert await office.balance() == SUM


async def test_one_centre_cannot_pay_for_another(office, payme, foreign, log_in):
    other = Books(await log_in(foreign), foreign)
    payme.code = await other.code()
    order = payme.order()
    assert await payme.error("CheckPerformTransaction", **order) == -31050


async def test_address_of_another_kind(payme):
    wrong = payme.path.replace("/payme/", "/click/")
    assert (await payme.client.post(wrong)).status_code == 404


async def test_cashier_cannot_repeat_an_online_payment(office, payme):
    """The same money would be on the balance twice."""
    answer = await office.pay(SUM, method="payme", expected=409)
    assert answer["code"] == "payment_online"
    await office.pay(1000, method="click")  # there is no contract with Click

    await payme.create()
    await payme.ok("PerformTransaction", id="t1")
    page = await office.call("GET", "/payments?method=payme")
    path = f"/payments/{page['items'][0]['id']}/cancel"
    answer = await office.call("POST", path, {"reason": "Xato"}, expected=409)
    assert answer["code"] == "payment_online"


async def test_days_and_list(office, payme, travel):
    for name in ("t1", "t2", "t3"):
        await payme.create(name)
    await payme.ok("PerformTransaction", id="t1")
    await payme.ok("PerformTransaction", id="t2")
    travel(TODAY + timedelta(days=1))
    await payme.ok("CancelTransaction", id="t2", reason=5)
    days = await office.call("GET", "/online-payments/days")
    assert [
        (row["day"], row["count"], Decimal(row["paid"]), Decimal(row["refunded"]))
        for row in days
    ] == [
        (str(TODAY + timedelta(days=1)), 0, 0, SUM),
        (str(TODAY), 2, 2 * SUM, 0),
    ]
    page = await office.call("GET", "/online-payments?provider=payme")
    assert page["total"] == 3
    page = await office.call("GET", "/online-payments?state=refunded")
    assert [row["external_id"] for row in page["items"]] == ["t2"]


async def test_abandoned_payments_are_closed(office, payme, travel):
    for name in ("paid", "left"):
        await payme.create(name)
    await payme.ok("PerformTransaction", id="paid")
    await close_all()
    assert (await payme.ok("CheckTransaction", id="left"))["state"] == 1
    travel(TODAY + timedelta(days=2))
    await close_all()
    assert (await payme.ok("CheckTransaction", id="left"))["state"] == -1
    assert (await payme.ok("CheckTransaction", id="paid"))["state"] == 2


def table(*rows) -> dict:
    workbook = Workbook()
    for row in rows:
        workbook.active.append(row)
    content = BytesIO()
    workbook.save(content)
    return {"file": ("list.xlsx", content.getvalue())}


async def test_comparison_with_their_list(office, payme):
    names = [f"5e730e8e0b852a417aa49ce{index}" for index in range(1, 5)]
    for name in names:
        await payme.create(name)
    for name in names[:3]:
        await payme.ok("PerformTransaction", id=name)
    unheard = "5f0a1b2c3d4e5f6a7b8c9d0e"
    files = table(
        ["Payme: to'lovlar ro'yxati"],
        ["№", "Tranzaksiya", "Summa"],
        [1, names[0], SUM],
        [2, names[1], SUM],
        [3, names[3], SUM],
        [4, unheard, SUM],
        ["Jami", None, 4 * SUM],
    )
    [provider] = [
        row
        for row in await office.call("GET", "/payment-providers")
        if row["kind"] == "payme"
    ]
    query = f"provider_id={provider['id']}&day_from={TODAY}&day_to={TODAY}"
    path = f"/online-payments/compare?{query}"
    response = await office.client.post(path, files=files)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["matched"] == 2
    assert [row["external_id"] for row in result["only_here"]] == [names[2]]
    assert [row["external_id"] for row in result["not_paid_here"]] == [names[3]]
    assert result["only_there"] == [unheard]

    response = await office.client.post(path, files=table(["salom"], ["dunyo"]))
    assert response.json()["code"] == "registry_unknown"


async def test_comparison_with_numbers(office, click):
    prepared = await click.call(0, click_trans_id="3100200300")
    await click.complete(prepared, click_trans_id="3100200300")
    [provider] = [
        row
        for row in await office.call("GET", "/payment-providers")
        if row["kind"] == "click"
    ]
    query = f"provider_id={provider['id']}&day_from={TODAY}&day_to={TODAY}"
    files = table(["ID", "Summa"], [3100200300, SUM], [3100200301, SUM], ["Jami: 2"])
    response = await office.client.post(
        f"/online-payments/compare?{query}", files=files
    )
    result = response.json()
    assert (result["matched"], result["only_there"]) == (1, ["3100200301"])


# --- parents --------------------------------------------------------------


async def test_parent_gets_links(office, own, payme, click, monkeypatch):
    from apps.auth.security import create_token
    from apps.db.session import AsyncSessionLocal
    from apps.messaging.models import TelegramAccount

    async with AsyncSessionLocal() as session:
        account = TelegramAccount(
            telegram_id=77, phone_number="+998907778899", name="Vali", language="uz"
        )
        session.add(account)
        await session.commit()
    token = create_token("family", {"telegram": 77})
    async with new_client(Authorization=f"Bearer {token}") as parent:
        page = (await parent.get(f"/family/students/{office.student}")).json()
        assert page["can_pay"] and page["code"] == payme.code
        path = f"/family/students/{office.student}/pay-links"
        links = (await parent.get(f"{path}?amount=250000")).json()
        urls = {link["provider"]: link["url"] for link in links}
        assert urls["uzum"] is None  # only the code, typed in their application
        words = b64decode(urls["payme"].rsplit("/", 1)[1]).decode().split(";")
        assert f"ac.student={payme.code}" in words and "a=25000000" in words
        assert f"transaction_param={payme.code}" in urls["click"]
        assert "amount=250000.00" in urls["click"]
        assert (await parent.get(f"{path}?amount=5")).status_code == 422
        stranger = f"/family/students/{own.free_student}/pay-links?amount=250000"
        assert (await parent.get(stranger)).status_code == 404
