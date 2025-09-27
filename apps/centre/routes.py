from fastapi import APIRouter, Depends, HTTPException, status
from typing import Annotated, List

from apps.users.models import Users

from .models import Centre
from .service import CentreService
from .schemas import CentreCreateSchema, CentreUpdateSchema, CentreReadSchema

from apps.dependencies import (
    SessionDependency,
    CommonParametersDependency,
)


from apps.branch.schemas import BranchReadSchema
from apps.branch.service import BranchService

from apps.course.schemas import CourseReadSchema
from apps.course.service import CourseService

from apps.student.schemas import StudentReadSchema
from apps.student.service import StudentService

from apps.users.schemas import UserReadSchema
from apps.users.service import UserService

from apps.auth.dependencies import RoleChecker
from apps.auth.utils import verify_centre
from apps.types import UserTypes


router = APIRouter()


# Will be removed in production Mode
@router.get("/", response_model=List[CentreReadSchema])
async def get_all_centres(
    session: SessionDependency, commons: CommonParametersDependency
) -> List[CentreReadSchema]:

    centres = await CentreService.get_all(session, commons)

    return centres


# Will be removed in Production Mode
@router.post("/", response_model=CentreReadSchema, status_code=status.HTTP_201_CREATED)
async def create_centre(
    centre_data: CentreCreateSchema, session: SessionDependency
) -> CentreReadSchema:

    created_centre = await CentreService.create(centre_data, session)

    return created_centre


@router.get("/{centre_id}", response_model=CentreReadSchema)
async def get_centre_by_id(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
    # get_current_user: Annotated[Users, Depends(RoleChecker())]
) -> CentreReadSchema | None:

    centre = await CentreService.get_by_id(centre_id, session)

    if not centre:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Centre not found"
        )

    return centre


@router.put(
    "/{centre_id}",
    response_model=CentreReadSchema,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(RoleChecker([UserTypes.CEO]))],
)
async def update_centre(
    centre_id: Annotated[str, Depends(verify_centre)],
    centre_data: CentreUpdateSchema,
    session: SessionDependency,
) -> CentreReadSchema | None:

    updated_centre = await CentreService.update(centre_id, centre_data, session)

    if not updated_centre:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Centre not found"
        )

    return updated_centre


@router.delete(
    "/{centre_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(RoleChecker([UserTypes.CEO]))],
)
async def delete_centre(centre_id: str, session: SessionDependency):

    res = await CentreService.delete(centre_id, session)

    if res is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Centre not found"
        )

    # return res # because it returns an empty dict


@router.get("/{centre_id}/branchs", response_model=List[BranchReadSchema])
async def get_centre_branchs(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
    commons: CommonParametersDependency,
) -> List[BranchReadSchema]:

    branchs = await BranchService.get_all_branchs_by_centre(centre_id, session, commons)
    if branchs is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Centre not found"
        )

    return branchs


@router.get("/{centre_id}/courses", response_model=List[CourseReadSchema])
async def get_centre_courses(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
    commons: CommonParametersDependency,
) -> List[CourseReadSchema]:

    courses = await CourseService.get_courses_by_centre(centre_id, session, commons)

    if courses is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Centre not found"
        )

    return courses


@router.get(
    "/{centre_id}/students",
    response_model=List[StudentReadSchema],
    dependencies=[
        Depends(RoleChecker([UserTypes.ADMIN, UserTypes.MANAGER, UserTypes.CEO]))
    ],
)
async def get_centre_students(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
    commons: CommonParametersDependency,
) -> List[StudentReadSchema]:

    students = await StudentService.get_students_by_centre(centre_id, session, commons)

    if students is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Centre not found"
        )

    return students


@router.get(
    "/{centre_id}/users",
    response_model=List[UserReadSchema],
    dependencies=[
        Depends(RoleChecker([UserTypes.CEO, UserTypes.HR, UserTypes.FINANCE]))
    ],
)
async def get_centre_users(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
    commons: CommonParametersDependency,
) -> List[UserReadSchema]:

    users = await UserService.get_users_by_centre(centre_id, session, commons)

    if users is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Centre not found"
        )

    return users


@router.get("/{centre_id}/ceo", response_model=UserReadSchema)
async def get_centre_ceo(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
) -> UserReadSchema | None:

    ceo = await UserService.get_ceo_by_centre(centre_id, session)

    if ceo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Centre not found"
        )

    return ceo
