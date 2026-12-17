"""Uzum Bank Merchant API: five webhooks with JSON, amounts in tiyin.

https://developer.uzumbank.uz/en/merchant
"""

import json
from datetime import timedelta
from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.online.gateway import (
    Gateway,
    Refused,
    Why,
    from_ms,
    from_tiyin,
    short_name,
    to_ms,
    to_tiyin,
)
from apps.online.models import OnlinePayment, PaymentProvider
from apps.online.payme import read_basic, same
from apps.types import OnlineState

ACCOUNT = "account"
LIFETIME = timedelta(minutes=30)
STATES = {
    OnlineState.CREATED: "CREATED",
    OnlineState.PAID: "CONFIRMED",
    OnlineState.CANCELLED: "REVERSED",
    OnlineState.REFUNDED: "REVERSED",
}
CODES = {
    Why.CLOSED: "10006",
    Why.NO_STUDENT: "10007",
    Why.WRONG_AMOUNT: "10011",
    Why.NO_PAYMENT: "10014",
    Why.EXISTS: "10010",
    Why.PAID: "10016",
    Why.CANCELLED: "10015",
}


class WebhookError(Exception):
    def __init__(self, code: str):
        self.code = code


async def answer(
    session: AsyncSession,
    provider: PaymentProvider,
    action: str,
    header: str,
    body: bytes,
) -> tuple[int, dict[str, Any]]:
    """The HTTP status and the answer."""
    reply: dict[str, Any] = {}
    try:
        login, password = read_basic(header)
        if not (same(login, provider.login or "") and same(password, provider.secret)):
            raise WebhookError("10001")
        try:
            data = json.loads(body)
        except ValueError:
            raise WebhookError("10002") from None
        if not isinstance(data, dict):
            raise WebhookError("10002")
        reply = {key: data[key] for key in ("serviceId", "transId") if key in data}
        if str(data.get("serviceId")) != provider.service_id:
            raise WebhookError("10006")
        gateway = Gateway(session, provider, LIFETIME)
        await gateway.enter()
        try:
            result = await ACTIONS[action](gateway, data)
        except (KeyError, TypeError, AttributeError, OverflowError):
            raise WebhookError("10005") from None
    except (WebhookError, Refused) as error:
        code = error.code if isinstance(error, WebhookError) else CODES[error.why]
        return 400, {**reply, "status": "FAILED", "errorCode": code}
    return 200, {**reply, **result}


async def _check(gateway: Gateway, data: dict[str, Any]) -> dict[str, Any]:
    student = await gateway.check(data["params"][ACCOUNT], None)
    return {
        "timestamp": to_ms(clock.now()),
        "status": "OK",
        "data": {
            "account": {"value": student.code},
            "fio": {"value": short_name(student)},
        },
    }


async def _create(gateway: Gateway, data: dict[str, Any]) -> dict[str, Any]:
    amount = from_tiyin(data["amount"])
    payment, is_new = await gateway.create(
        data["transId"], data["params"][ACCOUNT], amount, from_ms(data["timestamp"])
    )
    if not is_new:
        raise Refused(Why.EXISTS)
    return _describe(payment, "transTime")


async def _confirm(gateway: Gateway, data: dict[str, Any]) -> dict[str, Any]:
    payment = await gateway.get(data["transId"])
    await gateway.perform(payment)
    return _describe(payment, "confirmTime")


async def _reverse(gateway: Gateway, data: dict[str, Any]) -> dict[str, Any]:
    payment = await gateway.get(data["transId"])
    try:
        await gateway.cancel(payment)
    except Refused:
        raise WebhookError("10018") from None
    return _describe(payment, "reverseTime")


async def _status(gateway: Gateway, data: dict[str, Any]) -> dict[str, Any]:
    payment = await gateway.get(data["transId"])
    return _describe(payment, "transTime", "confirmTime", "reverseTime")


def _describe(payment: OnlinePayment, *times: str) -> dict[str, Any]:
    moments = {
        "transTime": payment.created_at,
        "confirmTime": payment.paid_at,
        "reverseTime": payment.cancelled_at,
    }
    return {
        "status": STATES[payment.state],
        "amount": to_tiyin(payment.amount),
        # They want an empty value, not a zero, for what has not happened.
        **{name: to_ms(moments[name]) or None for name in times},
    }


ACTIONS = {
    "check": _check,
    "create": _create,
    "confirm": _confirm,
    "reverse": _reverse,
    "status": _status,
}
