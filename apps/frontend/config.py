from fastapi import Request
from fastapi.templating import Jinja2Templates
from babel.numbers import format_currency, format_decimal

from apps.frontend.utils import get_flashed_messages


templates = Jinja2Templates(directory="apps/frontend/templates")

# Define your flash message injector
def inject_flash_messages(request: Request):
    return {"flashed_messages": get_flashed_messages(request)}

# Register it
templates.context_processors.append(inject_flash_messages)



def money_so_m(value, frac_digits=0, locale='uz_UZ'):
    pattern = f'#,##0.{"0"*frac_digits}'
    num = format_decimal(value, format=pattern, locale=locale)
    return f"{num} soʻm"


templates.env.filters['money_uz'] = money_so_m

    