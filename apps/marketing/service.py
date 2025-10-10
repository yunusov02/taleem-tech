from apps.service import BaseService

from .models import Leads

from .schemas import (
    LeadCreateSchema,
    LeadUpdateSchema,
    LeadReadSchema
)

class LeadService(BaseService[
    Leads, LeadCreateSchema, LeadUpdateSchema
]):
    model = Leads



