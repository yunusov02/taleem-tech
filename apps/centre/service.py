from .models import Centre
from apps.service import BaseService

from .schemas import (
    CentreCreateSchema, 
    CentreUpdateSchema, 
    CentreReadSchema
)

class CentreService(BaseService[Centre, CentreCreateSchema, CentreUpdateSchema]):
    model = Centre

