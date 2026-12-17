"""Click SHOP API: a form, signed with md5. First "prepare" (0), then "complete" (1).

https://docs.click.uz/shop-api and github.com/click-llc/click-integration-php
"""

import hashlib
from collections.abc import Mapping
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.online.gateway import Gateway, Refused, Why
from apps.online.models import OnlinePayment, PaymentProvider
from apps.online.payme import same
from apps.types import OnlineState

LIFETIME = timedelta(days=1)
PREPARE, COMPLETE = "0", "1"
SIGNED = (
    "click_trans_id",
    "service_id",
    "merchant_trans_id",
    "merchant_prepare_id",
    "amount",
    "action",
    "sign_time",
)
NOTES = {
    0: "Success",
    -1: "SIGN CHECK FAILED!",
    -2: "Incorrect parameter amount",
    -3: "Action not found",
    -4: "Already paid",
    -5: "User does not exist",
    -6: "Transaction does not exist",
    -8: "Error in request from click",
    -9: "Transaction cancelled",
}
CODES = {
    Why.CLOSED: -5,
    Why.NO_STUDENT: -5,
    Why.WRONG_AMOUNT: -2,
    Why.NO_PAYMENT: -6,
    Why.PAID: -4,
    Why.CANCELLED: -9,
}


def sign(form: Mapping[str, str], secret: str) -> str:
    """Over the words exactly as they came: "1000" and "1000.00" differ."""
    words = [form.get(name, "") for name in SIGNED]
    if form.get("action") != COMPLETE:
        words[3] = ""
    words.insert(2, secret)
    return hashlib.md5("".join(words).encode()).hexdigest()  # noqa: S324


async def answer(
    session: AsyncSession, provider: PaymentProvider, form: Mapping[str, str]
) -> dict[str, Any]:
    reply: dict[str, Any] = {
        "click_trans_id": _number(form.get("click_trans_id")),
        "merchant_trans_id": form.get("merchant_trans_id"),
    }
    try:
        code, more = await _handle(session, provider, form)
        reply.update(more)
    except Refused as error:
        code = CODES[error.why]
    return {**reply, "error": code, "error_note": NOTES[code]}


async def _handle(
    session: AsyncSession, provider: PaymentProvider, form: Mapping[str, str]
) -> tuple[int, dict[str, Any]]:
    action = form.get("action")
    needed = [name for name in SIGNED if name != "merchant_prepare_id"]
    if action == COMPLETE:
        needed += ["merchant_prepare_id", "error"]
    if any(not form.get(name) for name in (*needed, "sign_string")):
        return -8, {}
    if not same(form["sign_string"].lower(), sign(form, provider.secret)):
        return -1, {}
    if form["service_id"] != provider.service_id:
        return -8, {}
    if action not in (PREPARE, COMPLETE):
        return -3, {}

    try:
        amount = Decimal(form["amount"])
    except InvalidOperation:
        return -2, {}
    if not amount.is_finite():  # "NaN" is a number for Decimal
        return -2, {}
    gateway = Gateway(session, provider, LIFETIME)
    await gateway.enter()
    external_id = form["click_trans_id"]

    if action == PREPARE:
        payment, _ = await gateway.create(
            external_id, form["merchant_trans_id"], amount, clock.now()
        )
        _check_unfinished(payment)
        return 0, {"merchant_prepare_id": payment.number}

    payment = await gateway.get(external_id)
    if str(payment.number) != form["merchant_prepare_id"]:
        raise Refused(Why.NO_PAYMENT)
    if payment.amount != amount:
        return -2, {}
    _check_unfinished(payment)
    if (_number(form["error"]) or 0) < 0:  # the card has refused
        await gateway.cancel(payment)
        raise Refused(Why.CANCELLED)
    await gateway.perform(payment)
    return 0, {"merchant_confirm_id": payment.number}


def _check_unfinished(payment: OnlinePayment) -> None:
    if payment.state is OnlineState.PAID:
        raise Refused(Why.PAID)
    if payment.state is not OnlineState.CREATED:
        raise Refused(Why.CANCELLED)


def _number(value: str | None) -> int | None:
    try:
        return int(value or "")
    except ValueError:
        return None
