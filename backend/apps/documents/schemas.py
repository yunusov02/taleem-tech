import uuid
from datetime import date

from pydantic import Field

from apps.schemas import Input, Output


class ContractTemplateRead(Output):
    text: str
    usual_text: str
    words: list[str]  # what may stand in braces


class ContractTemplateInput(Input):
    text: str = Field(min_length=20, max_length=30_000)


class ContractRead(Output):
    id: uuid.UUID
    number: int
    student_id: uuid.UUID
    enrollment_id: uuid.UUID
    signed_on: date
