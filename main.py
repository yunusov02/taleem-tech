from fastapi import FastAPI
from apps.db.engine import create_db_and_tables


from apps.centre.routes import router as CentreRouter
from apps.branch.routes import router as BranchRouter
from apps.room.routes import router as RoomRouter
from apps.course.routes import router as CourseRouter
from apps.student.routes import studentrouter as StudentRouter
from apps.student.routes import studentInfoRouter as StundentInfoRouter
from apps.users.routes import router as UserRouter
from apps.auth.routes import router as AuthRouter

VERSION = "v1"

API_PREFIX = f"/api/{VERSION}"


app = FastAPI(
    title="The Taleem ERP",
    # openapi_url="/openapi.json,
    # docs_url="/docs",         
    docs_url=f"{API_PREFIX}/docs",
    redoc_url=f"{API_PREFIX}/redoc",
    openapi_url=f"{API_PREFIX}/openapi.json"
)


app.include_router(CentreRouter, prefix=f"{API_PREFIX}/centres", tags=["Centres"])
app.include_router(BranchRouter, prefix=f"{API_PREFIX}/branchs", tags=["Branchs"])
app.include_router(RoomRouter, prefix=f"{API_PREFIX}/rooms", tags=["Rooms"])
app.include_router(CourseRouter, prefix=f"{API_PREFIX}/courses", tags=["Course"])
app.include_router(StudentRouter, prefix=f"{API_PREFIX}/students", tags=["Student"])
app.include_router(StundentInfoRouter, prefix=f"{API_PREFIX}/studentinfo", tags=["StudentInfo"])
app.include_router(UserRouter, prefix=f"{API_PREFIX}/users", tags=["Users"])
app.include_router(AuthRouter, prefix=f"{API_PREFIX}/auth", tags=["Auth"])


@app.get("/")
async def root():
    return {"message": "The Taleem ERP"}

