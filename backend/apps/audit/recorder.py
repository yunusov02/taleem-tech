"""Writes the audit log by watching what a session is about to save."""

from typing import Any

from pydantic_core import to_jsonable_python
from sqlalchemy import inspect
from sqlmodel import Session

from apps.audit.models import AuditLog
from apps.types import AuditAction

# These tables are logs themselves: rows are only ever added.
LOGS = {
    "audit_log",
    "ledger_entry",
    "cash_entry",
    "coin_entry",
    "lead_stage_change",
    "phone_call",
    "risk_check",
    "instalment_part",  # the plan says it all, and parts are never changed
    "webhook_delivery",
    # What somebody asks the AI is between the two of them.
    "assistant_chat",
    "assistant_turn",
    "assistant_call",
    # And what colleagues write to each other is between them.
    "chat",
    "chat_member",
    "chat_message",
    "chat_picture",
}
# Created in bulk, and the row already says who created it and when.
BULK = {
    "lesson",
    "lesson_attendance",
    "homework_mark",
    "exam_result",
    "arrival",
    "message",
    "online_payment",
}
# Secrets, the bytes of a picture, and where a student lives: whoever does not agree
# to it any more must not find the point in the log.
HIDDEN = {
    "password_hash",
    "secret",
    "hook_key",
    "refresh_hash",
    "key_hash",
    "previous_hash",
    "content",
    "latitude",
    "longitude",
}
NOISE = {"id", "centre_id", "created_at", "updated_at"}


def _columns(row: Any) -> list[str]:
    return [a.key for a in inspect(type(row)).column_attrs if a.key not in NOISE]


def _readable(key: str, value: Any) -> Any:
    return "***" if key in HIDDEN and value else to_jsonable_python(value)


def _changes(row: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    old, new = {}, {}
    for key in _columns(row):
        history = inspect(row).attrs[key].history
        if history.has_changes():
            before = history.deleted[0] if history.deleted else None
            old[key] = _readable(key, before)
            new[key] = _readable(key, getattr(row, key))
    return old, new


def record(
    session: Session, row: Any, action: AuditAction, old: dict, new: dict
) -> None:
    """For changes that `record_changes` cannot see, such as link tables."""
    scope = session.info["scope"]
    session.add(
        AuditLog(
            centre_id=scope.centre_id,
            membership_id=scope.membership_id,
            roles=", ".join(scope.roles),
            action=action,
            entity=row.__tablename__,
            entity_id=row.id,
            old=old,
            new=new,
        )
    )


def record_changes(session: Session) -> None:
    changes = []
    for row in session.new:
        # Link tables have no id: `record` is called for those that matter.
        if hasattr(row, "id") and row.__tablename__ not in LOGS | BULK:
            values = {key: _readable(key, getattr(row, key)) for key in _columns(row)}
            new = {key: value for key, value in values.items() if value is not None}
            changes.append((row, AuditAction.CREATE, {}, new))

    for row in session.dirty:
        if hasattr(row, "id") and row.__tablename__ not in LOGS:
            old, new = _changes(row)
            if new:
                deleted = old.get("deleted_at", "") is None
                action = AuditAction.DELETE if deleted else AuditAction.UPDATE
                changes.append((row, action, old, new))

    for row in session.deleted:
        if hasattr(row, "id") and row.__tablename__ not in LOGS:
            old = {key: _readable(key, getattr(row, key)) for key in _columns(row)}
            changes.append((row, AuditAction.DELETE, old, {}))

    for change in changes:
        record(session, *change)
