from sqlalchemy import select

from src.apps.users.models import Users
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.service import BaseService
from src.core.types import UserTypes

from .models import Centre
from .schemas import (
    CentreCreateSchema,
    CentreReadSchema,
    CentreReadWithCEO,
    CentreUpdateSchema,
)


class CentreService(BaseService[Centre, CentreCreateSchema, CentreUpdateSchema]):
    model = Centre

    @classmethod
    async def get_centres_with_ceo(
        cls,
        session: SessionDependency,
        commons: CommonParametersDependency | None = None,
    ) -> list[CentreReadWithCEO]:

        statement = (
            select(Centre, Users)
            .join(Users, Centre.id == Users.centre_id)
            .where(Users.title == UserTypes.CEO)
        )

        results = await session.exec(statement)

        rows = results.all()

        centres_with_ceo: list[CentreReadWithCEO] = [
            CentreReadWithCEO(
                centre_id=centre.id,
                centre_name=centre.name,
                centre_phone=centre.phone,
                centre_description=centre.description,
                ceo_id=ceo.id,
                ceo_name=ceo.full_name,
                ceo_email=ceo.email,
                ceo_phone_number=ceo.phone_number,
            )
            for centre, ceo in rows
        ]

        return centres_with_ceo
