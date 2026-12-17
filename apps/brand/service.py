"""The own address of a centre: who may have it, and whether it works."""

import asyncio
import logging
import secrets
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import or_, update
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.tenancy import Tenant
from apps.brand import dns, hosts
from apps.brand.models import CentreDomain
from apps.centre.models import Centre
from apps.crud import save
from apps.db.redis import count_attempt
from apps.db.session import AsyncSessionLocal
from apps.errors import ApiError, ErrorCode, not_found
from apps.types import DomainProblem, DomainState

logger = logging.getLogger(__name__)

CHECKS = 20  # in ten minutes
# So long we look by ourselves whether the records have been written.
PATIENCE = timedelta(days=14)
ONCE_A_DAY = timedelta(hours=23)
# A certificate that was refused is asked for again later: there is a limit for it.
NEXT_CERTIFICATE = timedelta(hours=6)


async def find_domain(session: AsyncSession) -> CentreDomain | None:
    """Of the centre that the session is bound to."""
    return (await session.exec(select(CentreDomain))).first()


async def describe(row: CentreDomain) -> dict[str, Any]:
    proof = {"kind": "TXT", "host": f"{dns.PROOF_AT}.{row.name}", "value": row.proof}
    try:
        ours = sorted(await dns.find_ours())
    except dns.Silent:
        ours = []
    return {
        **row.model_dump(),
        "records": [
            proof,
            *(
                {
                    "kind": "AAAA" if ":" in address else "A",
                    "host": row.name,
                    "value": address,
                }
                for address in ours
            ),
        ],
    }


async def choose(tenant: Tenant, name: str) -> CentreDomain:
    row = await find_domain(tenant.session)
    if row and row.name == name:
        return row
    await remove(tenant, commit=False)
    row = CentreDomain(name=name, proof=f"tizm-{secrets.token_hex(16)}")
    await save(tenant.session, row)
    return row


async def remove(tenant: Tenant, *, commit: bool = True) -> None:
    """Links lead to our address again, and the server forgets the name."""
    for row in (await tenant.session.exec(select(CentreDomain))).all():
        await tenant.session.delete(row)
    tenant.centre.domain = None
    await save(tenant.session, tenant.centre, commit=commit)
    hosts.forget()


async def check_now(tenant: Tenant) -> CentreDomain:
    if await count_attempt(f"domain:{tenant.centre.id}", 600) > CHECKS:
        raise ApiError(ErrorCode.TOO_MANY_ATTEMPTS)
    row = await find_domain(tenant.session)
    if row is None:
        raise not_found("Domain")
    await check(row.id)
    await tenant.session.refresh(row)
    return row


# --- the check: the other centres must be visible for it -------------------


def _where_to(view: dns.View, ours: frozenset[str]) -> DomainProblem | None:
    if not view.addresses:
        return DomainProblem.NO_ADDRESS
    # One wrong address is enough: half of the visitors would come there.
    return None if view.addresses <= ours else DomainProblem.WRONG_ADDRESS


async def _take_over(
    session: AsyncSession, row: CentreDomain, view: dns.View
) -> DomainProblem | None:
    """The name may have been sold: then the proof of the former owner is gone."""
    statement = select(CentreDomain).where(
        CentreDomain.name == row.name,
        CentreDomain.state != DomainState.WAITING_DNS,
        CentreDomain.id != row.id,
    )
    holder = (await session.exec(statement)).first()
    if holder is None:
        return None
    if holder.proof in view.texts:
        return DomainProblem.TAKEN
    await _let_go(session, holder, DomainProblem.NO_PROOF)
    await session.flush()
    return None


async def _let_go(
    session: AsyncSession, row: CentreDomain, problem: DomainProblem
) -> None:
    row.state, row.problem = DomainState.WAITING_DNS, problem
    await _link(session, row, None)


async def _link(session: AsyncSession, row: CentreDomain, name: str | None) -> None:
    """Where links of the centre lead from now on."""
    of_centre = update(Centre).where(Centre.id == row.centre_id)
    await session.exec(of_centre.values(domain=name))


async def check(domain_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as session:
        row = await session.get(CentreDomain, domain_id)
        if row is None:
            return
        name = row.name
        await session.rollback()  # nothing is held while we wait for the answers
        try:
            view, ours = await asyncio.gather(dns.look(name), dns.find_ours())
        except dns.Silent:
            view = None

        row = await session.get(
            CentreDomain, domain_id, populate_existing=True, with_for_update=True
        )
        if row is None:  # removed in the meantime
            return
        if row.problem is not DomainProblem.CERTIFICATE:
            row.checked_at = clock.now()  # otherwise the next try would move away
        is_waiting = row.state is DomainState.WAITING_DNS
        if view is None:
            # It may be our own network: what works goes on working.
            if is_waiting:
                row.problem = DomainProblem.SILENT
        elif not is_waiting:
            # The proof was needed once. People tidy up such records.
            problem = _where_to(view, ours)
            if problem:
                await _let_go(session, row, problem)
        elif row.proof not in view.texts:
            row.problem = DomainProblem.NO_PROOF
        else:
            row.problem = _where_to(view, ours) or await _take_over(session, row, view)
            if row.problem is None:
                row.state = DomainState.WAITING_CERTIFICATE
        await save(session, row)
    hosts.forget()


async def check_all() -> None:
    now = clock.now()
    statement = select(CentreDomain.id).where(
        or_(
            (CentreDomain.state == DomainState.WAITING_DNS)
            & (CentreDomain.created_at > now - PATIENCE),
            (CentreDomain.state != DomainState.WAITING_DNS)
            & (CentreDomain.checked_at < now - ONCE_A_DAY),
        )
    )
    async with AsyncSessionLocal() as session:
        found = (await session.exec(statement)).all()
    for domain_id in found:
        try:
            await check(domain_id)
        except Exception:
            logger.exception("The own address %s was not checked", domain_id)


# --- for deploy/domains.sh, which works as root ----------------------------


async def list_for_server() -> list[tuple[str, str]]:
    """Names that the server answers to. `new` ones need a certificate, `wait`: it was
    refused not long ago."""
    statement = (
        select(CentreDomain)
        .join(Centre, Centre.id == CentreDomain.centre_id)
        .where(CentreDomain.state != DomainState.WAITING_DNS, Centre.is_active)
        .order_by(CentreDomain.name)
    )
    soon = clock.now() - NEXT_CERTIFICATE
    async with AsyncSessionLocal() as session:
        return [
            (
                row.name,
                (
                    "wait"
                    if row.problem and row.checked_at > soon
                    else "live" if row.state is DomainState.LIVE else "new"
                ),
            )
            for row in (await session.exec(statement)).all()
        ]


async def tell_result(name: str, is_live: bool) -> None:
    """What the server has made of it."""
    statement = select(CentreDomain).where(
        CentreDomain.name == name, CentreDomain.state != DomainState.WAITING_DNS
    )
    async with AsyncSessionLocal() as session:
        row = (await session.exec(statement.with_for_update())).first()
        if row is None:
            return
        if is_live:
            row.state, row.problem = DomainState.LIVE, None
            await _link(session, row, name)
        else:
            row.problem, row.checked_at = DomainProblem.CERTIFICATE, clock.now()
        await session.commit()
