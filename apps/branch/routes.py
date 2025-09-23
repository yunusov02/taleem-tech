from typing import List
from fastapi import APIRouter, HTTPException, status

from apps.dependencies import SessionDependency, CommonParametersDependency

from .models import Branch
from .service import BranchService

from .schemas import (
    BranchCreateSchema,
    BranchReadSchema,
    BranchUpdateSchema
)

from apps.room.schemas import RoomReadSchema
from apps.room.service import RoomService

from apps.student.schemas import StudentReadSchema
from apps.student.service import StudentService

router = APIRouter()


@router.get("/", response_model=List[BranchReadSchema])
async def get_all_branches(
    session: SessionDependency, 
    commons: CommonParametersDependency
) -> List[BranchReadSchema] | None:

    branchs = await BranchService.get_all_branchs(session, commons)

    return branchs


@router.get("/{branch_id}", response_model=BranchReadSchema)
async def get_branch_by_id(
    branch_id: str, 
    session: SessionDependency
) -> BranchReadSchema | dict:

    branch = await BranchService.get_branch_by_id(branch_id, session)

    if branch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="The branch not found"
        )

    return branch


@router.post(
    "/", 
    response_model=BranchReadSchema, 
    status_code=status.HTTP_201_CREATED
)
async def create_branch(
    branch_data: BranchCreateSchema, 
    session: SessionDependency
) -> BranchReadSchema | dict:

    new_branch = await BranchService.create_branch(branch_data, session)
    
    return new_branch


@router.put("/{branch_id}", response_model=BranchReadSchema)
async def update_branch(
    branch_id: str, 
    branch_data: BranchUpdateSchema, 
    session: SessionDependency
) -> BranchReadSchema | dict:

    updated_branch = await BranchService.update_branch(branch_id, branch_data, session)

    if updated_branch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="The branch not found"
        )

    return updated_branch


@router.delete("/{branch_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_branch(branch_id: str, session: SessionDependency):
    branch_to_delete = await BranchService.delete_branch(branch_id, session)

    if branch_to_delete is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="The branch not found"
        )



@router.get("/{branch_id}/rooms", response_model=List[RoomReadSchema])
async def get_branch_rooms(
    branch_id: str, 
    session: SessionDependency, 
    commons: CommonParametersDependency
) -> List[RoomReadSchema] | None:

    rooms = await RoomService.get_rooms_by_branch(branch_id, session, commons)
    return rooms


@router.get("/{branch_id}/students", response_model=List[StudentReadSchema])
async def get_branch_students(
    branch_id: str, 
    session: SessionDependency, 
    commons: CommonParametersDependency
) -> List[StudentReadSchema] | None:

    students = await StudentService.get_students_by_branch(branch_id, session, commons)
    return students

