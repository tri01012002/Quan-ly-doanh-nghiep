"""Money in: treatment plans, payments and refunds, receipts, customer accounts and debts, cash drawer."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, status

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import (
    ClosingIn,
    InstallmentsIn,
    PackageSaleIn,
    ItemDone,
    PaymentIn,
    PlanCancel,
    PlanIn,
    PlanItemIn,
    PlanItemUpdate,
    PlanUpdate,
    VoidIn,
)
from spa.services import finance, packages
from spa.tenancy import load_branch

router = APIRouter(prefix="/finance", tags=["finance"])


def _plan(session, ctx, plan_id: str) -> dict:
    return finance.get_plan(session, ctx, plan_id)


@router.post("/plans", status_code=status.HTTP_201_CREATED)
def create_plan(body: PlanIn, session: SessionDep, ctx: ContextDep) -> dict:
    data = body.model_dump()
    items = data.pop("items")
    plan = finance.create_plan(session, ctx, items=items, **data)
    return _plan(session, ctx, plan.id)


@router.get("/plans/{plan_id}")
def get_plan(plan_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return _plan(session, ctx, plan_id)


@router.patch("/plans/{plan_id}")
def update_plan(plan_id: str, body: PlanUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    finance.update_plan(session, ctx, plan_id, **body.model_dump(exclude_unset=True))
    return _plan(session, ctx, plan_id)


@router.post("/plans/{plan_id}/accept")
def accept_plan(plan_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    finance.accept_plan(session, ctx, plan_id)
    return _plan(session, ctx, plan_id)


@router.post("/plans/{plan_id}/cancel")
def cancel_plan(plan_id: str, body: PlanCancel, session: SessionDep, ctx: ContextDep) -> dict:
    finance.cancel_plan(session, ctx, plan_id, body.reason)
    return _plan(session, ctx, plan_id)


@router.post("/plans/{plan_id}/items")
def add_item(plan_id: str, body: PlanItemIn, session: SessionDep, ctx: ContextDep) -> dict:
    finance.add_item(session, ctx, plan_id, body.model_dump())
    return _plan(session, ctx, plan_id)


@router.put("/plans/{plan_id}/installments")
def set_installments(plan_id: str, body: InstallmentsIn, session: SessionDep, ctx: ContextDep) -> dict:
    finance.set_installments(session, ctx, plan_id, [i.model_dump() for i in body.installments])
    return _plan(session, ctx, plan_id)


@router.patch("/plan-items/{item_id}")
def update_item(item_id: str, body: PlanItemUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    item = finance.update_item(session, ctx, item_id, **body.model_dump(exclude_unset=True))
    return _plan(session, ctx, item.plan_id)


@router.post("/plan-items/{item_id}/cancel")
def cancel_item(item_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    item = finance.cancel_item(session, ctx, item_id)
    return _plan(session, ctx, item.plan_id)


@router.post("/plan-items/{item_id}/done")
def complete_item(item_id: str, body: ItemDone, session: SessionDep, ctx: ContextDep) -> dict:
    item = finance.complete_item(session, ctx, item_id, **body.model_dump())
    return _plan(session, ctx, item.plan_id)


@router.post("/plan-items/{item_id}/undo")
def undo_item(item_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    item = finance.undo_item(session, ctx, item_id)
    return _plan(session, ctx, item.plan_id)


@router.get("/customers/{customer_id}")
def customer_account(customer_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return finance.customer_account(session, ctx, customer_id)


@router.get("/debts")
def debts(branch_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return finance.debts(session, ctx, branch_id)


@router.post("/payments", status_code=status.HTTP_201_CREATED)
def record_payment(body: PaymentIn, session: SessionDep, ctx: ContextDep) -> dict:
    payment = finance.record_payment(session, ctx, **body.model_dump())
    return finance.receipt(session, ctx, payment.id)


@router.get("/payments/{payment_id}/receipt")
def receipt(payment_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return finance.receipt(session, ctx, payment_id)


@router.post("/payments/{payment_id}/void")
def void_payment(payment_id: str, body: VoidIn, session: SessionDep, ctx: ContextDep) -> dict:
    finance.void_payment(session, ctx, payment_id, body.reason)
    return finance.receipt(session, ctx, payment_id)


@router.post("/payments/{payment_id}/confirm")
def confirm_payment(payment_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    finance.confirm_payment(session, ctx, payment_id)
    return finance.receipt(session, ctx, payment_id)


@router.get("/day")
def day_summary(branch_id: str, day: date, session: SessionDep, ctx: ContextDep) -> dict:
    return finance.day_summary(session, ctx, branch_id, day)


@router.get("/drawer")
def drawer(branch_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return finance.drawer(session, ctx, branch_id)


@router.post("/drawer/close")
def close_drawer(body: ClosingIn, session: SessionDep, ctx: ContextDep) -> dict:
    data = body.model_dump()
    closing = finance.close_drawer(session, ctx, data.pop("branch_id"), **data)
    return finance.closing_out(session, closing)


@router.get("/closings")
def closings(branch_id: str, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return finance.closings(session, ctx, branch_id)


@router.post("/packages/sell", status_code=status.HTTP_201_CREATED)
def sell_package(body: PackageSaleIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Sell a service package to a customer: it becomes an accepted plan, one line per session."""
    plan = packages.sell(session, ctx, **body.model_dump())
    return _plan(session, ctx, plan.id)


@router.get("/customers/{customer_id}/sessions")
def sessions_left(customer_id: str, branch_id: str, session: SessionDep, ctx: ContextDep,
                  service_id: str | None = None) -> list[dict]:
    """Package sessions (and plan lines) the customer can still use, per service."""
    branch = load_branch(session, ctx, branch_id)
    return packages.sessions_left(session, ctx, customer_id, service_id=service_id, branch_timezone=branch.timezone)
