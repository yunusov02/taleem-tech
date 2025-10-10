import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from apps.settings import BASE_DIR
from apps.db.engine import create_db_and_tables
from apps.routes import api_router, API_PREFIX
from apps.middleware import register_middleware
from views.main import views


app = FastAPI(
    title="The Taleem ERP",
    docs_url=f"{API_PREFIX}/docs",
    redoc_url=f"{API_PREFIX}/redoc",
    openapi_url=f"{API_PREFIX}/openapi.json"
)

register_middleware(app)


app.include_router(api_router)

# views
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, 'static')), name="static")

app.include_router(views, include_in_schema=False)



