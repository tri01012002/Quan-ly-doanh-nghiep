"""Services customers have and had: the list of whoever does the work, adding, correcting and finishing."""

from __future__ import annotations

from fastapi import APIRouter, status

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import CustomerServiceDone, CustomerServiceIn, CustomerServiceUpdate
from spa.services import customer_services, finance

router = APIRouter(prefix="/customer-services", tags=["customer services"])


@router.get("")
def listing(branch_id: str, session: SessionDep, ctx: ContextDep, state: str | None = None, customer_id: str | None = None,
            q: str | None = None, days: int = 60) -> dict:
    return customer_services.listing(session, ctx, branch_id=branch_id, state=state, customer_id=customer_id, q=q, days=days)


@router.get("/customers")
def customers(session: SessionDep, ctx: ContextDep, q: str | None = None) -> list[dict]:
    return customer_services.customers_to_serve(session, ctx, q)


@router.post("", status_code=status.HTTP_201_CREATED)
def add(body: CustomerServiceIn, session: SessionDep, ctx: ContextDep) -> dict:
    return customer_services.add(session, ctx, **body.model_dump())


@router.patch("/{item_id}")
def update(item_id: str, body: CustomerServiceUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    return customer_services.update(session, ctx, item_id, **body.model_dump(exclude_unset=True))


@router.post("/{item_id}/complete")
def complete(item_id: str, body: CustomerServiceDone, session: SessionDep, ctx: ContextDep) -> dict:
    return customer_services.complete(session, ctx, item_id, **body.model_dump())


@router.post("/{item_id}/cancel")
def cancel(item_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    item = finance.cancel_item(session, ctx, item_id)
    return {"id": item.id, "status": item.status}


@router.patch("/visits/{booking_id}")
def visit_notes(booking_id: str, body: CustomerServiceDone, session: SessionDep, ctx: ContextDep) -> dict:
    return customer_services.visit_notes(session, ctx, booking_id, **body.model_dump(exclude_unset=True))


@router.get("/{row_id}/history")
def history(row_id: str, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return customer_services.history(session, ctx, row_id)
