from fastapi import FastAPI

from apps.admin_setup import admin_setup
from apps.assistant.mcp import mcp
from apps.assistant.oauth import oauth
from apps.brand.routes import brand_files
from apps.errors import ErrorBody, register_errors
from apps.middleware_setup import register_middleware
from apps.monitoring import start_monitoring
from apps.open.app import OPEN_PREFIX, open_api
from apps.routes import (
    API_PREFIX,
    api_router,
    family_api_router,
    public_api_router,
)
from apps.site.routes import own_pages
from apps.site.routes import pages as site_pages

start_monitoring()

app = FastAPI(
    title="tizm.qtest.uz",
    docs_url=f"{API_PREFIX}/docs",
    redoc_url=f"{API_PREFIX}/redoc",
    openapi_url=f"{API_PREFIX}/openapi.json",
    # Every error has the same shape, see apps/errors.py.
    responses={"4XX": {"model": ErrorBody}, 422: {"model": ErrorBody}},
)


register_errors(app)
register_middleware(app)
app.include_router(public_api_router)
app.include_router(family_api_router)
app.include_router(api_router)
app.include_router(site_pages)  # HTML for everybody, not a part of the API
# What nginx asks for under the own address of a centre: deploy/own-domain.conf.
app.include_router(own_pages)
app.include_router(brand_files)
# For other programs, at the addresses that their standards ask for.
app.include_router(oauth)
app.include_router(mcp)
app.mount(OPEN_PREFIX, open_api)
admin_setup(app)
