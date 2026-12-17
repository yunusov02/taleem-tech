"""A receipt for a payment: 80 mm wide, for the printers of cash desks."""

import uuid
from collections.abc import Callable
from typing import Any

from sqlmodel import select

from apps import clock
from apps.auth.tenancy import Tenant
from apps.centre.models import CentreLogo
from apps.documents.paper import Paper, money
from apps.documents.words import Language
from apps.enrollment.models import Enrollment
from apps.group.models import Group
from apps.group.service import TAKES_PLACE
from apps.online.models import OnlinePayment
from apps.online.service import receipt_url
from apps.payments.billing import get_balance
from apps.payments.models import Payment
from apps.types import PaymentKind, PaymentStatus

WIDTH = 80
MARGIN = 5


async def get_receipt(tenant: Tenant, payment: Payment, language: Language) -> Paper:
    """`payment` comes with its student and the person who took the money."""
    session = tenant.session
    groups = (
        select(Group.name)
        .join(Enrollment, Enrollment.group_id == Group.id)
        .where(
            Enrollment.student_id == payment.student_id,
            Enrollment.status.in_(TAKES_PLACE),
            Enrollment.deleted_at.is_(None),
        )
        .order_by(Group.name)
    )
    online = select(OnlinePayment).where(OnlinePayment.payment_id == payment.id)
    logo = select(CentreLogo).where(CentreLogo.id == tenant.centre.logo_id)
    facts = {
        "groups": ", ".join((await session.exec(groups)).all()),
        "balance": await get_balance(session, payment.student_id),
        "logo": (await session.exec(logo)).first() if tenant.centre.logo_id else None,
        "fiscal": receipt_url((await session.exec(online)).first()),
        "centre": tenant.centre,
    }
    # The length of the paper is known only after everything has been written on it.
    long = _draw(payment, facts, language, height=600)
    return _draw(payment, facts, language, height=long.y + MARGIN)


def number_of(payment_id: uuid.UUID) -> str:
    return payment_id.hex[:8].upper()


def _draw(
    payment: Payment, facts: dict[str, Any], language: Language, height: float
) -> Paper:
    paper = Paper(language, size=(WIDTH, height), margin=MARGIN)
    paper.set_auto_page_break(False)
    centre = facts["centre"]
    if facts["logo"]:
        paper.picture(facts["logo"].content, width=24, height=14)
        paper.ln(2)
    paper.line_of(centre.name, bold=True, size=13, align="C", height=6)
    if centre.phone:
        paper.line_of(centre.phone, size=9, align="C")
    paper.ln(2)
    is_refund = payment.kind is PaymentKind.REFUND
    title = paper.say("refund" if is_refund else "receipt")
    paper.line_of(f"{title} № {number_of(payment.id)}", bold=True, align="C")
    if payment.status is PaymentStatus.CANCELLED:
        paper.line_of(paper.say("cancelled"), bold=True, size=13, align="C", height=7)
    _rule(paper)

    paid_at = payment.paid_at.astimezone(clock.TIMEZONE)
    row = _rows(paper)
    row("day", f"{paid_at:%d.%m.%Y %H:%M}")
    row("student", payment.student.name)
    row("code", payment.student.code)
    row("groups", facts["groups"])
    row("method", paper.say(payment.method.value))
    row("cashier", payment.created_by.name if payment.created_by else None)
    row("comment", payment.comment)
    _rule(paper)
    amount = f"{money(payment.amount)} {paper.say('sum')}"
    paper.line_of(amount, bold=True, size=17, align="C", height=9)
    _rule(paper)
    balance = f"{money(facts['balance'])} {paper.say('sum')}"
    row("balance", balance, day=f"{clock.today():%d.%m.%Y}")

    paper.ln(2)
    if facts["fiscal"]:
        size = 30
        paper.qr(facts["fiscal"], x=(WIDTH - size) / 2, y=paper.y, size=size)
        paper.set_y(paper.y + size + 1)
        paper.line_of(paper.say("fiscal"), size=8, align="C")
    else:
        paper.line_of(paper.say("not_fiscal"), size=8, align="C")
    return paper


def _rule(paper: Paper) -> None:
    paper.ln(2)
    paper.set_dash_pattern(dash=1, gap=1)
    paper.line(paper.l_margin, paper.y, paper.w - paper.r_margin, paper.y)
    paper.set_dash_pattern()
    paper.ln(2)


def _rows(paper: Paper) -> Callable[..., None]:
    def row(word: str, value: str | None, **values: str) -> None:
        if not value:
            return
        top, name = paper.y, 27
        paper.set_font("Noto", size=8.5)
        paper.multi_cell(name, 4.6, paper.say(word, **values), new_x="LMARGIN")
        bottom = paper.y
        paper.set_xy(paper.l_margin + name, top)
        paper.multi_cell(0, 4.6, value, align="R", new_x="LMARGIN", new_y="NEXT")
        paper.set_y(max(paper.y, bottom))

    return row
