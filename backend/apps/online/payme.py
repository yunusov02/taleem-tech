"""Payme Merchant API: JSON-RPC 2.0, amounts in tiyin, moments in milliseconds.

https://developer.help.paycom.uz/metody-merchant-api/
"""

import hmac
import json
from base64 import b64decode
from datetime import timedelta
from typing import Any

from sqlalchemy.orm import joinedload
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.crud import save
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
from apps.types import OnlineState

ACCOUNT = "student"  # the name of the field in the settings of the cash box
LIFETIME = timedelta(hours=12)

STATES = {
    OnlineState.CREATED: 1,
    OnlineState.PAID: 2,
    OnlineState.CANCELLED: -1,
    OnlineState.REFUNDED: -2,
}
MESSAGES = {
    -32700: ("JSON noto'g'ri", "Неверный JSON"),
    -32600: ("So'rov to'liq emas", "Неполный запрос"),
    -32601: ("Bunday metod yo'q", "Метод не найден"),
    -32504: ("Ruxsat yo'q", "Недостаточно прав"),
    -31001: ("Summa noto'g'ri", "Неверная сумма"),
    -31003: ("To'lov topilmadi", "Транзакция не найдена"),
    -31008: ("Bu amalni bajarib bo'lmaydi", "Невозможно выполнить операцию"),
    -31050: ("Bunday kodli o'quvchi yo'q", "Ученик с таким кодом не найден"),
    -31051: ("Markaz hozir to'lov qabul qilmaydi", "Центр сейчас не принимает оплату"),
}
CODES = {
    Why.CLOSED: -31051,
    Why.NO_STUDENT: -31050,
    Why.WRONG_AMOUNT: -31001,
    Why.NO_PAYMENT: -31003,
    Why.CANCELLED: -31008,
}


class RpcError(Exception):
    def __init__(self, code: int):
        self.code = code


def read_basic(header: str) -> tuple[str, str]:
    """Login and password of `Authorization: Basic ...`."""
    scheme, _, encoded = header.partition(" ")
    try:
        login, _, password = b64decode(encoded, validate=True).decode().partition(":")
    except ValueError:
        return "", ""
    return (login, password) if scheme.lower() == "basic" else ("", "")


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


async def answer(
    session: AsyncSession, provider: PaymentProvider, header: str, body: bytes
) -> dict[str, Any]:
    """Always a 200: for Payme any other status is a broken server."""
    try:
        request = json.loads(body)
    except ValueError:
        request = None
    try:
        if not same(read_basic(header)[1], provider.secret):
            raise RpcError(-32504)
        if request is None:
            raise RpcError(-32700)
        if not isinstance(request, dict) or not isinstance(request.get("params"), dict):
            raise RpcError(-32600)
        handler = METHODS.get(request.get("method"))
        if handler is None:
            raise RpcError(-32601)
        gateway = Gateway(session, provider, LIFETIME)
        await gateway.enter()
        try:
            result = await handler(gateway, request["params"])
        except (KeyError, TypeError, AttributeError, OverflowError):
            raise RpcError(-32600) from None
    except (RpcError, Refused) as error:
        code = error.code if isinstance(error, RpcError) else CODES[error.why]
        uz, ru = MESSAGES[code]
        problem: dict[str, Any] = {
            "code": code,
            "message": {"uz": uz, "ru": ru, "en": ru},
        }
        if code <= -31050:
            problem["data"] = ACCOUNT
        result = {"error": problem}
    else:
        result = {"result": result}
    name = request.get("id") if isinstance(request, dict) else None
    return {"jsonrpc": "2.0", "id": name, **result}


async def _check(gateway: Gateway, params: dict[str, Any]) -> dict[str, Any]:
    amount = from_tiyin(params["amount"])
    student = await gateway.check(params["account"].get(ACCOUNT), amount)
    result = {"allow": True, "additional": {"name": short_name(student)}}
    if gateway.provider.ikpu:
        item = {
            "title": "O'quv kursi uchun to'lov",
            "price": params["amount"],
            "count": 1,
            "code": gateway.provider.ikpu,
            "package_code": gateway.provider.package_code,
            "vat_percent": gateway.provider.vat_percent,
        }
        result["detail"] = {"receipt_type": 0, "items": [item]}
    return result


async def _create(gateway: Gateway, params: dict[str, Any]) -> dict[str, Any]:
    amount, at = from_tiyin(params["amount"]), from_ms(params["time"])
    if clock.now() - at > LIFETIME:
        raise RpcError(-31008)
    code = params["account"].get(ACCOUNT)
    payment, _ = await gateway.create(params["id"], code, amount, at)
    if payment.state is not OnlineState.CREATED:
        raise RpcError(-31008)
    return _describe(payment, "create_time")


async def _perform(gateway: Gateway, params: dict[str, Any]) -> dict[str, Any]:
    payment = await gateway.get(params["id"])
    if payment.state is not OnlineState.PAID:
        await gateway.perform(payment)
    return _describe(payment, "perform_time")


async def _cancel(gateway: Gateway, params: dict[str, Any]) -> dict[str, Any]:
    payment = await gateway.get(params["id"])
    if payment.state in (OnlineState.CREATED, OnlineState.PAID):
        await gateway.cancel(payment, params.get("reason"))
    return _describe(payment, "cancel_time")


async def _status(gateway: Gateway, params: dict[str, Any]) -> dict[str, Any]:
    payment = await gateway.get(params["id"])
    times = ("create_time", "perform_time", "cancel_time")
    return {**_describe(payment, *times), "reason": payment.cancel_reason}


async def _statement(gateway: Gateway, params: dict[str, Any]) -> dict[str, Any]:
    statement = (
        select(OnlinePayment)
        .where(
            OnlinePayment.provider_id == gateway.provider.id,
            OnlinePayment.external_time >= from_ms(params["from"]),
            OnlinePayment.external_time <= from_ms(params["to"]),
        )
        .options(joinedload(OnlinePayment.student))
        .order_by(OnlinePayment.external_time, OnlinePayment.number)
    )
    times = ("create_time", "perform_time", "cancel_time")
    return {
        "transactions": [
            {
                "id": payment.external_id,
                "time": to_ms(payment.external_time),
                "amount": to_tiyin(payment.amount),
                "account": {ACCOUNT: payment.student.code},
                "reason": payment.cancel_reason,
                **_describe(payment, *times),
            }
            for payment in (await gateway.session.exec(statement)).all()
        ]
    }


async def _receipt(gateway: Gateway, params: dict[str, Any]) -> dict[str, Any]:
    """The tax office has registered the receipt. One for paying, one for a refund."""
    payment = await gateway.get(params["id"])
    if params["type"] not in ("PERFORM", "CANCEL"):
        raise RpcError(-32600)
    payment.receipts = {**payment.receipts, params["type"]: params["fiscal_data"]}
    await save(gateway.session, payment)
    return {"success": True}


def _describe(payment: OnlinePayment, *times: str) -> dict[str, Any]:
    moments = {
        "create_time": payment.created_at,
        "perform_time": payment.paid_at,
        "cancel_time": payment.cancelled_at,
    }
    return {
        "transaction": str(payment.number),
        "state": STATES[payment.state],
        **{name: to_ms(moments[name]) for name in times},
    }


METHODS = {
    "CheckPerformTransaction": _check,
    "CreateTransaction": _create,
    "PerformTransaction": _perform,
    "CancelTransaction": _cancel,
    "CheckTransaction": _status,
    "GetStatement": _statement,
    "SetFiscalData": _receipt,
}
