"""Money in: treatment plans, payments and refunds, receipts, customer accounts and debts, cash drawer."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, BackgroundTasks, Request, Response, status
from pydantic import Field

from spa.api.deps import ContextDep, ExportReason, SessionDep, client_ip
from spa.schemas.api import (
    ClosingIn,
    DecisionIn,
    InstallmentsIn,
    PackageSaleIn,
    ItemDone,
    PaymentIn,
    PeriodLockIn,
    PlanCancel,
    PlanIn,
    PlanItemIn,
    PlanItemUpdate,
    PlanUpdate,
    QuoteSend,
    RefundRequestIn,
    VoidIn,
    _In,
)
from spa.errors import InvalidRequest
from spa.services import auto_invoices, finance, guard, invoices, packages, periods, receivables, security
from spa.tenancy import load_branch

router = APIRouter(prefix="/finance", tags=["finance"])


@router.get("/period-lock")
def period_lock(session: SessionDep, ctx: ContextDep) -> dict:
    """Books closed through which day, and every close / reopen."""
    return periods.status(session, ctx)


@router.put("/period-lock")
def set_period_lock(body: PeriodLockIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Owner: close the books through a day (or reopen, with a reason)."""
    return periods.set_lock(session, ctx, body.locked_through, body.reason)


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
    plan = finance._plan(session, ctx, item.plan_id)
    auto_invoices.after_change(session, ctx.organization_id, plan.branch_id, plan.customer_id)
    return _plan(session, ctx, item.plan_id)


@router.post("/plan-items/{item_id}/undo")
def undo_item(item_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    item = finance.undo_item(session, ctx, item_id)
    return _plan(session, ctx, item.plan_id)


@router.get("/customers/{customer_id}")
def customer_account(customer_id: str, request: Request, session: SessionDep, ctx: ContextDep) -> dict:
    account = finance.customer_account(session, ctx, customer_id)
    security.record(session, ctx, "account", customer_id, ip=client_ip(request))
    return account


@router.get("/debts")
def debts(branch_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return guard.hide(session, ctx, finance.debts(session, ctx, branch_id))


@router.post("/payments", status_code=status.HTTP_201_CREATED)
def record_payment(body: PaymentIn, session: SessionDep, ctx: ContextDep, background: BackgroundTasks) -> dict:
    if body.kind == "refund":
        # Refunds go through /finance/refund-requests: one person asks, another approves.
        raise InvalidRequest("Refunds need a request and an approval", code="refund_needs_approval")
    payment = finance.record_payment(session, ctx, **body.model_dump())
    made = auto_invoices.after_change(session, ctx.organization_id, payment.branch_id, payment.customer_id)
    background.add_task(invoices.transmit_in_background, made)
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


# ---------------------------------------------------------------- quotes


@router.post("/plans/{plan_id}/send")
def send_quote(plan_id: str, body: QuoteSend, session: SessionDep, ctx: ContextDep) -> dict:
    finance.send_quote(session, ctx, plan_id, valid_until=body.valid_until)
    return _plan(session, ctx, plan_id)


@router.get("/plans/{plan_id}/versions/{version}")
def plan_version(plan_id: str, version: int, session: SessionDep, ctx: ContextDep) -> dict:
    return finance.plan_version(session, ctx, plan_id, version)


@router.get("/quotes")
def quotes(branch_id: str, session: SessionDep, ctx: ContextDep, state: str | None = None) -> list[dict]:
    return guard.hide(session, ctx, finance.quotes(session, ctx, branch_id, state))


# ---------------------------------------------------------------- discounts above the free limit


class DiscountIn(_In):
    discount_vnd: int = Field(gt=0, le=10_000_000_000)
    reason: str = Field(min_length=1, max_length=500)


@router.get("/discount-requests")
def discount_requests(branch_id: str, session: SessionDep, ctx: ContextDep, status: str | None = None) -> list[dict]:
    """Large discounts: what was asked, why, by whom, and who decided."""
    return finance.discount_requests(session, ctx, branch_id, status or None)


@router.post("/plan-items/{item_id}/discount-request", status_code=status.HTTP_201_CREATED)
def request_discount(item_id: str, body: DiscountIn, session: SessionDep, ctx: ContextDep) -> dict:
    row = finance.request_discount(session, ctx, item_id, **body.model_dump())
    return _plan(session, ctx, row["plan_id"])


@router.post("/discount-requests/{request_id}/approve")
def approve_discount(request_id: str, body: DecisionIn, session: SessionDep, ctx: ContextDep) -> dict:
    return finance.decide_discount(session, ctx, request_id, approve=True, note=body.note)


@router.post("/discount-requests/{request_id}/reject")
def reject_discount(request_id: str, body: DecisionIn, session: SessionDep, ctx: ContextDep) -> dict:
    return finance.decide_discount(session, ctx, request_id, approve=False, note=body.note)


# ---------------------------------------------------------------- refunds with approval


@router.get("/refund-requests")
def refund_requests(branch_id: str, session: SessionDep, ctx: ContextDep, status: str | None = "pending",
                    customer_id: str | None = None) -> list[dict]:
    return finance.refund_requests(session, ctx, branch_id, status or None, customer_id)


@router.get("/customers/{customer_id}/refund-options")
def refund_options(customer_id: str, session: SessionDep, ctx: ContextDep, branch_id: str | None = None) -> dict:
    """What the customer can be refunded for (account, plans, services done), to pick the transaction."""
    return finance.refund_options(session, ctx, customer_id, branch_id)


@router.post("/refund-requests", status_code=status.HTTP_201_CREATED)
def request_refund(body: RefundRequestIn, session: SessionDep, ctx: ContextDep) -> dict:
    request = finance.request_refund(session, ctx, **body.model_dump())
    return finance.refund_requests_out(session, ctx, [request])[0]


@router.post("/refund-requests/{request_id}/approve")
def approve_refund(request_id: str, body: DecisionIn, session: SessionDep, ctx: ContextDep) -> dict:
    payment = finance.approve_refund(session, ctx, request_id, body.note)
    return finance.receipt(session, ctx, payment.id)


@router.post("/refund-requests/{request_id}/reject")
def reject_refund(request_id: str, body: DecisionIn, session: SessionDep, ctx: ContextDep) -> dict:
    request = finance.reject_refund(session, ctx, request_id, body.note)
    return finance.refund_requests_out(session, ctx, [request])[0]


# ---------------------------------------------------------------- receivables report


@router.get("/receivables")
def receivables_report(start: date, end: date, session: SessionDep, ctx: ContextDep,
                       branch_id: str | None = None) -> dict:
    return receivables.report(session, ctx, start_day=start, end_day=end, branch_id=branch_id)


@router.get("/receivables/export")
def receivables_export(start: date, end: date, request: Request, why: ExportReason, session: SessionDep, ctx: ContextDep,
                       branch_id: str | None = None) -> Response:
    text = receivables.export_csv(session, ctx, start_day=start, end_day=end, branch_id=branch_id)
    guard.log_export(session, ctx, "Công nợ phải thu", why, rows=max(0, text.count("\n") - 1), ip=client_ip(request))
    return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="phai-thu-{start}-{end}.csv"'})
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
