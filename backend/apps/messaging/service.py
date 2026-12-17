from typing import Any

from sqlalchemy import ColumnElement, or_
from sqlalchemy.orm import joinedload
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.crud import one_at_a_time, save
from apps.errors import ApiError, ErrorCode
from apps.messaging import channels
from apps.messaging.models import Message
from apps.messaging.schemas import RuleInput
from apps.messaging.templates import DEFAULTS, FOR_STAFF, unknown_fields
from apps.messaging.triggers import get_rules
from apps.settings import settings
from apps.types import MessageKind

WITH_STUDENT = (joinedload(Message.student),)

# A message says what its reader may otherwise not see.
_SECRETS = {
    MessageKind.DEBT: Permission.PAYMENTS_READ,
    MessageKind.INSTALMENT: Permission.PAYMENTS_READ,
    MessageKind.INSTALMENT_LATE: Permission.PAYMENTS_READ,
    MessageKind.DAILY_REPORT: Permission.SETTINGS_MANAGE,
    MessageKind.MISSED_CALL: Permission.CALLS_READ,
    MessageKind.NEW_CANDIDATE: Permission.STAFF_MANAGE,
    MessageKind.DOCUMENT_ENDS: Permission.STAFF_MANAGE,
    MessageKind.LEAVE_ASKED: Permission.STAFF_MANAGE,
    MessageKind.LEAVE_ANSWERED: Permission.STAFF_MANAGE,
}


def readable(tenant: Tenant) -> list[ColumnElement[bool]]:
    hidden = [kind for kind, needs in _SECRETS.items() if not tenant.can(needs)]
    # Who writes to whom in a chat is nobody else's business.
    rules: list[ColumnElement[bool]] = [Message.kind != MessageKind.CHAT]
    if hidden:
        rules.append(Message.kind.not_in(hidden))
    if not tenant.can(Permission.LEADS_READ):
        rules.append(Message.lead_id.is_(None))
    if not tenant.can(Permission.STUDENTS_MANAGE):
        rules.append(or_(Message.student_id.is_(None), Message.lead_id.is_not(None)))
    return rules


async def describe_rules(session: AsyncSession) -> dict[str, Any]:
    rules = await get_rules(session)
    return {
        "rules": [
            {
                "kind": kind,
                "is_enabled": rule.is_enabled,
                "use_sms": rule.use_sms,
                "text": rule.text,
                "default_text": DEFAULTS[kind].text,
                "words": sorted(DEFAULTS[kind].fields),
            }
            for kind, rule in rules.items()
        ],
        "telegram_bot": (
            settings.TELEGRAM_BOT_NAME if channels.has_telegram() else None
        ),
        "has_sms": channels.has_sms(),
    }


async def change_rules(tenant: Tenant, changes: list[RuleInput]) -> None:
    for change in changes:
        if unknown := unknown_fields(change.kind, change.text or ""):
            words = ", ".join(f"{{{word}}}" for word in unknown)
            raise ApiError(ErrorCode.MESSAGE_UNKNOWN_WORDS, words=words)
    await one_at_a_time(tenant.session, "message-rules")
    rules = await get_rules(tenant.session)
    for change in changes:
        rule = rules[change.kind]
        rule.is_enabled = change.is_enabled
        # Those who work here have Telegram, and the report is too long for an SMS.
        rule.use_sms = change.use_sms and change.kind not in FOR_STAFF
        # The usual text may become better later, so it is not copied.
        usual = DEFAULTS[change.kind].text
        rule.text = None if change.text in (None, "", usual) else change.text
    await save(tenant.session, *(rules[change.kind] for change in changes))
