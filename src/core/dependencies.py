from typing import Annotated

from fastapi import Depends, HTTPException, Path, Query, status
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.engine import AsyncSessionLocal

from .settings import oauth2_scheme


async def get_session() -> AsyncSession:  # type: ignore
    async with AsyncSessionLocal() as session:
        yield session


SessionDependency = Annotated[AsyncSession, Depends(get_session)]


class _CommonParameters:

    def __init__(
        self,
        q: str | None = Query(None, description="Search Query"),
        skip: int = Query(0, ge=0, description="Records to skip"),
        limit: int = Query(20, ge=1, le=100, description="Records to return"),
    ):
        self.q = q
        self.skip = skip
        self.limit = limit


CommonParametersDependency = Annotated[_CommonParameters, Depends()]


OAuth2PasswordBearerDependency = Annotated[str, Depends(oauth2_scheme)]
