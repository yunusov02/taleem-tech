from fastapi import FastAPI
from apps.routes import api_router, public_api_router, API_PREFIX

from apps.middleware_setup import register_middleware
from apps.frontend_setup import frontend_setup
from apps.admin_setup import admin_setup

app = FastAPI(
    title="tizm.qtest.uz",
    docs_url=f"{API_PREFIX}/docs",
    redoc_url=f"{API_PREFIX}/redoc",
    openapi_url=f"{API_PREFIX}/openapi.json"
)

# middleware
register_middleware(app)

# api
app.include_router(public_api_router)
app.include_router(api_router)

# frontend
frontend_setup(app)

# admin setup
admin_setup(app)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="localhost",
        port=8000,
        reload=True,
        log_level="info",
    )
