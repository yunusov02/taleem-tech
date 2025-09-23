from fastapi import APIRouter, HTTPException, status

from apps.dependencies import SessionDependency

from .models import Student, StudentInfo
from .schemas import *
from .service import StudentService, StudentInfoService

studentrouter = APIRouter()
studentInfoRouter = APIRouter()


@studentrouter.get("/{student_id}", response_model=StudentReadSchema)
async def get_student_by_id(
    student_id: str, 
    session: SessionDependency
) -> StudentReadSchema | None:
    
    student = await StudentService.get_student_by_id(student_id, session)

    if student is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Student not found"
        )

    return student

@studentrouter.post("/", response_model=StudentReadSchema, status_code=status.HTTP_201_CREATED)
async def create_student(
    student_data: StudentCreateSchema, 
    session: SessionDependency
) -> StudentReadSchema | None:

    new_student = await StudentService.create_student(student_data, session)
    return new_student

@studentrouter.put("/{student_id}", response_model=StudentReadSchema)
async def update_student(
    student_id: str, 
    student_data: StudentUpdateSchema, 
    session: SessionDependency
) -> StudentReadSchema | None:

    student_to_update = await StudentService.update_student(student_id, student_data, session)

    if student_to_update is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Student not found"
        )

    return student_to_update

@studentrouter.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_student(
    student_id, 
    session: SessionDependency
) -> None:

    student_to_delete = await StudentService.delete_student(student_id, session)

    if student_to_delete is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Student not found"
        )




# ==============================Student INFO ================================================ #


@studentInfoRouter.get("/{student_info_id}", response_model=StudentInfoReadSchema)
async def get_student_info(
    student_info_id: str, 
    session: SessionDependency
) -> StudentInfoReadSchema | None:
    
    student_info = await StudentInfoService.get_student_info_by_id(student_info_id, session)
    
    if not student_info:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Student info not found"
        )
    
    return student_info


@studentInfoRouter.post(
    "/", 
    response_model=StudentInfoReadSchema, 
    status_code=status.HTTP_201_CREATED
)
async def create_student_info(
    student_info_data: StudentInfoCreateSchema, 
    session: SessionDependency
) -> StudentInfoReadSchema | None:
    
    return await StudentInfoService.create_student(student_info_data, session)


@studentInfoRouter.put("/{student_info_id}", response_model=StudentInfoReadSchema)
async def update_student_info(
    student_info_id: str, 
    student_info_data: StudentInfoUpdateSchema, 
    session: SessionDependency
) -> StudentInfoReadSchema | None:
    
    updated = await StudentInfoService.update_student_info(student_info_id, student_info_data, session)
    
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Student info not found"
        )
    
    return updated