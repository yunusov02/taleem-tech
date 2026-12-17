"""Students and parents. They have no account: the phone number says whose they are.

Telegram has confirmed the number. Whoever the office has written down with it, as a
student or as a parent, belongs to this person, in every centre.
"""

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends
from sqlalchemy import ColumnElement, or_
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.auth.security import decode_token
from apps.auth.session import TokenDependency
from apps.centre.models import Centre
from apps.db.session import Scope, SessionDependency, enter_centre
from apps.errors import ApiError, ErrorCode, not_found
from apps.student.models import Guardian, Student, StudentGuardian
from apps.telegram.accounts import find_account
from apps.types import StudentStatus

TOKEN_KIND = "family"


@dataclass
class Family:
    session: AsyncSession  # bound to no centre until `enter`
    phone_number: str

    def own(self) -> list[ColumnElement[bool]]:
        children = (
            select(StudentGuardian.student_id)
            .join(Guardian, Guardian.id == StudentGuardian.guardian_id)
            .where(
                Guardian.phone_number == self.phone_number,
                Guardian.deleted_at.is_(None),
            )
        )
        return [
            or_(Student.phone_number == self.phone_number, Student.id.in_(children)),
            Student.status.in_((StudentStatus.ACTIVE, StudentStatus.FROZEN)),
            Student.deleted_at.is_(None),
            Centre.is_active,
        ]

    async def students(self) -> list[tuple[Student, Centre]]:
        statement = (
            select(Student, Centre)
            .join(Centre, Centre.id == Student.centre_id)
            .where(*self.own())
            .order_by(Student.created_at, Student.id)
        )
        return list((await self.session.exec(statement)).all())

    async def enter(self, student_id: uuid.UUID) -> Student:
        """From now on the session sees only the centre of this student."""
        statement = (
            select(Student)
            .join(Centre, Centre.id == Student.centre_id)
            .where(Student.id == student_id, *self.own())
        )
        student = (await self.session.exec(statement)).first()
        if student is None:
            raise not_found("Student")
        await enter_centre(self.session, Scope(student.centre_id))
        return student


async def get_family(token: TokenDependency, session: SessionDependency) -> Family:
    payload = decode_token(TOKEN_KIND, token) or {}
    # The number may have gone to somebody else since the token was given.
    account = await find_account(session, payload.get("telegram", 0))
    if account is None:
        raise ApiError(ErrorCode.UNAUTHORIZED, headers={"WWW-Authenticate": "Bearer"})
    return Family(session, account.phone_number)


FamilyDependency = Annotated[Family, Depends(get_family)]
