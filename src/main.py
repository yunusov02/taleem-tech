from fastapi import FastAPI

from src.admin_setup import admin_setup
from src.core.routes import API_PREFIX, api_router
from src.frontend_setup import frontend_setup
from src.middleware_setup import register_middleware
from src.tasks_setup import start_scheduler

app = FastAPI(
    title="The Taleem ERP",
    docs_url=f"{API_PREFIX}/docs",
    redoc_url=f"{API_PREFIX}/redoc",
    openapi_url=f"{API_PREFIX}/openapi.json",
)

# middleware
register_middleware(app)

# api routes
app.include_router(api_router)

# frontend setup
frontend_setup(app)

# admin setup
admin_setup(app)


# scheduler setup
start_scheduler(app)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="localhost",
        port=8000,
        reload=True,
        log_level="info",
    )
