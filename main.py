from fastapi import FastAPI
from apps.db.engine import create_db_and_tables

from apps.routes import api_router, API_PREFIX




app = FastAPI(
    title="The Taleem ERP",
    docs_url=f"{API_PREFIX}/docs",
    redoc_url=f"{API_PREFIX}/redoc",
    openapi_url=f"{API_PREFIX}/openapi.json"
)


app.include_router(api_router)

