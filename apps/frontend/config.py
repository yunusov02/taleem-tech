from fastapi import Request
from fastapi.templating import Jinja2Templates
from apps.frontend.utils import get_flashed_messages

templates = Jinja2Templates(directory="apps/frontend/templates")

# Define your flash message injector
def inject_flash_messages(request: Request):
    return {"flashed_messages": get_flashed_messages(request)}

# Register it
templates.context_processors.append(inject_flash_messages)
