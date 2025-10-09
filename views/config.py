import os

from fastapi.templating import Jinja2Templates

from apps.settings import BASE_DIR



TEMPLATE_DIR = os.path.join(BASE_DIR, 'templates')


templates = Jinja2Templates(directory=TEMPLATE_DIR)
