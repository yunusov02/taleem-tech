from datetime import date
from typing import Any

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.auth.models import Membership, MembershipRole, Role
from apps.auth.permissions import DEFAULT_ROLES
from apps.auth.security import hash_password
from apps.centre.models import Centre, CentreSettings, CustomField
from apps.centre.schemas import CentreInput, Owner
from apps.errors import bad_request
from apps.marketing.models import LeadStage
from apps.types import CustomFieldEntity, CustomFieldType, LeadStageKind, RoleCode
from apps.users.models import User

DEFAULT_LEAD_STAGES = [
    ("Yangi", LeadStageKind.OPEN),
    ("Bog'lanildi", LeadStageKind.OPEN),
    ("Sinov darsiga yozildi", LeadStageKind.OPEN),
    ("Sinov darsiga keldi", LeadStageKind.OPEN),
    ("O'quvchi bo'ldi", LeadStageKind.WON),
    ("Yo'qotildi", LeadStageKind.LOST),
]


async def create_centre(
    session: AsyncSession, data: CentreInput, owner: Owner
) -> tuple[Centre, Membership]:
    """A centre that is ready to work: rules, roles, lead stages and its director.

    The caller commits. If the director's phone number is already registered, that
    person gets one more centre and keeps their own password.
    """
    centre = Centre(**data.model_dump())
    session.add(centre)
    await session.flush()
    own = {"centre_id": centre.id}

    roles = {
        code: Role(
            **own,
            code=code,
            name=role.name,
            permissions=sorted(role.permissions),
            own_groups_only=role.own_groups_only,
        )
        for code, role in DEFAULT_ROLES.items()
    }
    session.add(CentreSettings(**own))
    session.add_all(roles.values())
    session.add_all(
        LeadStage(**own, name=name, position=position, kind=kind)
        for position, (name, kind) in enumerate(DEFAULT_LEAD_STAGES)
    )

    statement = select(User).where(User.phone_number == owner.phone_number)
    user = (await session.exec(statement)).first()
    if user is None:
        user = User(
            **owner.model_dump(exclude={"password"}),
            password_hash=hash_password(owner.password),
        )
        session.add(user)
    await session.flush()

    membership = Membership(**own, user_id=user.id)
    session.add(membership)
    await session.flush()
    session.add(
        MembershipRole(
            **own, membership_id=membership.id, role_id=roles[RoleCode.CEO].id
        )
    )
    await session.flush()
    return centre, membership


async def get_settings(session: AsyncSession) -> CentreSettings:
    """Settings of the centre the session is bound to."""
    return (await session.exec(select(CentreSettings))).one()


def _is_valid(field: CustomField, value: Any) -> bool:
    match field.type:
        case CustomFieldType.NUMBER:
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        case CustomFieldType.BOOLEAN:
            return isinstance(value, bool)
        case CustomFieldType.SELECT:
            return value in field.options
        case CustomFieldType.DATE:
            try:
                date.fromisoformat(value)
            except (TypeError, ValueError):
                return False
            return True
    return isinstance(value, str)


async def check_custom_values(
    session: AsyncSession, entity: CustomFieldEntity, values: dict[str, Any]
) -> dict[str, Any]:
    """Values without the empty ones, or 400 if one does not fit its field."""
    statement = select(CustomField).where(CustomField.entity == entity)
    fields = {field.key: field for field in (await session.exec(statement)).all()}
    values = {key: value for key, value in values.items() if value not in (None, "")}

    if unknown := values.keys() - fields.keys():
        raise bad_request(f"Unknown custom fields: {', '.join(sorted(unknown))}")
    for key, field in fields.items():
        if key in values and not _is_valid(field, values[key]):
            raise bad_request(f"Wrong value for the custom field '{key}'")
        if field.is_required and key not in values:
            raise bad_request(f"The custom field '{key}' is required")
    return values
