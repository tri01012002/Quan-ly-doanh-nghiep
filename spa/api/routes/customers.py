"""Customers."""

from __future__ import annotations

from fastapi import APIRouter, Query, status

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import CustomerIn, CustomerOut, CustomerUpdate
from spa.services import customers

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("", response_model=list[CustomerOut])
def search_customers(session: SessionDep, ctx: ContextDep, q: str | None = None,
                     limit: int = Query(default=50, ge=1, le=200)):
    """Search by name or phone number."""
    return customers.search_customers(session, ctx, q=q, limit=limit)


@router.post("", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(body: CustomerIn, session: SessionDep, ctx: ContextDep):
    return customers.create_customer(session, ctx, **body.model_dump())


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: str, session: SessionDep, ctx: ContextDep):
    return customers.get_customer(session, ctx, customer_id)


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: str, body: CustomerUpdate, session: SessionDep, ctx: ContextDep):
    return customers.update_customer(session, ctx, customer_id, **body.model_dump(exclude_unset=True))
