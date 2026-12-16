from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import http_exception_handler
from sqlalchemy.exc import IntegrityError

from apps.admin_setup import admin_setup
from apps.errors import integrity_error
from apps.middleware_setup import register_middleware
from apps.routes import API_PREFIX, api_router, public_api_router

app = FastAPI(
    title="tizm.qtest.uz",
    docs_url=f"{API_PREFIX}/docs",
    redoc_url=f"{API_PREFIX}/redoc",
    openapi_url=f"{API_PREFIX}/openapi.json",
)


@app.exception_handler(IntegrityError)
async def broken_rule(request: Request, error: IntegrityError) -> Response:
    """A database rule that was broken before `save` could explain it."""
    return await http_exception_handler(request, integrity_error(error))


register_middleware(app)
app.include_router(public_api_router)
app.include_router(api_router)
admin_setup(app)
