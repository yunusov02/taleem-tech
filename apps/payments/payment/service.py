from apps.service import BaseService

from .models import Payment
from .schemas import (
    PaymentReadSchema,
    PaymentCreateSchema,
    PaymentUpdateSchema
)

class PaymentService(
    BaseService[Payment, PaymentCreateSchema, PaymentUpdateSchema]
):
    model = Payment

