import uuid
from typing import Annotated

from fastapi import APIRouter, status

from apps.auth.permissions import Permission
from apps.auth.tenancy import TenantDependency, can, owned
from apps.crud import soft_delete
from apps.documents import contract
from apps.documents.models import Contract
from apps.documents.paper import FILE, answer
from apps.documents.schemas import (
    ContractRead,
    ContractTemplateInput,
    ContractTemplateRead,
)
from apps.enrollment.models import Enrollment
from apps.student.models import Student

contracts = APIRouter()
contract_template = APIRouter(dependencies=[can(Permission.SETTINGS_MANAGE)])

# Addresses and phone numbers are in it, so it is not for teachers.
MANAGE = can(Permission.STUDENTS_MANAGE)
OwnedContract = Annotated[Contract, owned(Contract, "contract_id")]


@contract_template.get("", response_model=ContractTemplateRead)
async def get_template(tenant: TenantDependency):
    return await contract.describe_template(tenant)


@contract_template.put("", response_model=ContractTemplateRead)
async def change_template(data: ContractTemplateInput, tenant: TenantDependency):
    """Contracts that have been made keep their text."""
    await contract.change_template(tenant, data.text)
    return await contract.describe_template(tenant)


@contract_template.post("/preview", **FILE)
async def preview(data: ContractTemplateInput, tenant: TenantDependency):
    return answer(contract.preview(tenant, data.text), "shartnoma")


@contracts.get("", response_model=list[ContractRead], dependencies=[MANAGE])
async def list_contracts(student_id: uuid.UUID, tenant: TenantDependency):
    await tenant.check((Student, student_id))
    return await contract.get_contracts(tenant, student_id)


@contracts.post(
    "/{enrollment_id}",
    response_model=ContractRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def make_contract(
    enrollment: Annotated[Enrollment, owned(Enrollment, "enrollment_id")],
    tenant: TenantDependency,
):
    """For one place in a group, with the next number."""
    return await contract.make_contract(tenant, enrollment)


@contracts.get("/{contract_id}/file", dependencies=[MANAGE], **FILE)
async def get_file(document: OwnedContract):
    return answer(contract.draw(document.text), f"shartnoma-{document.number}")


@contracts.delete(
    "/{contract_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_contract(document: OwnedContract, tenant: TenantDependency) -> None:
    """The number is not used again."""
    await soft_delete(tenant.session, document)
