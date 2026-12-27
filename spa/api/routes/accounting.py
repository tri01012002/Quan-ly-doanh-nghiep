"""Accounting integration (sync queue, field mapping, reconciliation, journal entries and their trace) and the
tax figures approved in steps (Điều 3)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Request, Response

from spa.api.deps import ContextDep, ExportReason, SessionDep, client_ip
from spa.schemas.api import AccountingConnectionIn, AccountingMappingIn, SandboxEditIn, TaxReopenIn
from spa.services import accounting, guard, tax_periods

router = APIRouter(tags=["accounting"])


@router.get("/accounting/connection")
def get_connection(session: SessionDep, ctx: ContextDep) -> dict:
    return accounting.connection_out(session, ctx)


@router.put("/accounting/connection")
def put_connection(body: AccountingConnectionIn, session: SessionDep, ctx: ContextDep) -> dict:
    return accounting.update_connection(session, ctx, **body.model_dump(exclude_unset=True))


@router.put("/accounting/mapping")
def put_mapping(body: AccountingMappingIn, session: SessionDep, ctx: ContextDep) -> dict:
    return accounting.set_mapping(session, ctx, {k: [r.model_dump() for r in v] for k, v in body.mapping.items()})


@router.post("/accounting/mapping/reset")
def reset_mapping(session: SessionDep, ctx: ContextDep) -> dict:
    return accounting.reset_mapping(session, ctx)


@router.get("/accounting/preview")
def preview(entity: str, session: SessionDep, ctx: ContextDep, source_id: str | None = None) -> dict:
    return accounting.preview(session, ctx, entity, source_id)


@router.post("/accounting/sync")
def sync_now(session: SessionDep, ctx: ContextDep) -> dict:
    return accounting.run_now(session, ctx)


@router.get("/accounting/queue")
def get_queue(session: SessionDep, ctx: ContextDep, status: str | None = None, entity: str | None = None) -> list[dict]:
    return accounting.queue(session, ctx, status=status, entity=entity)


@router.get("/accounting/queue/{item_id}")
def get_item(item_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return accounting.item_detail(session, ctx, item_id)


@router.post("/accounting/queue/{item_id}/resend")
def resend(item_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return accounting.resend(session, ctx, item_id)


@router.get("/accounting/reconciliation")
def reconciliation(start: date, end: date, session: SessionDep, ctx: ContextDep) -> dict:
    return accounting.reconcile(session, ctx, start=start, end=end)


@router.get("/accounting/reconciliation/export")
def reconciliation_export(start: date, end: date, request: Request, why: ExportReason, session: SessionDep, ctx: ContextDep) -> Response:
    text = accounting.reconcile_csv(session, ctx, start=start, end=end)
    guard.log_export(session, ctx, "Đối soát kế toán", why, rows=max(0, text.count("\n") - 1), ip=client_ip(request))
    return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="doi-soat-ke-toan-{start}-{end}.csv"'})


@router.get("/accounting/ledger")
def get_ledger(session: SessionDep, ctx: ContextDep, entity: str | None = None, q: str | None = None) -> list[dict]:
    return accounting.ledger(session, ctx, entity=entity, q=q)


@router.get("/accounting/ledger/{remote_id}")
def trace(remote_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return accounting.trace(session, ctx, remote_id)


@router.post("/accounting/ledger/{remote_id}/sandbox-edit")
def sandbox_edit(remote_id: str, body: SandboxEditIn, session: SessionDep, ctx: ContextDep) -> dict:
    return accounting.sandbox_edit(session, ctx, remote_id, field=body.field, value=body.value)


@router.get("/tax/periods/{period}")
def tax_period(period: str, session: SessionDep, ctx: ContextDep) -> dict:
    return tax_periods.get(session, ctx, period)


@router.post("/tax/periods/{period}/prepare")
def tax_prepare(period: str, session: SessionDep, ctx: ContextDep) -> dict:
    return tax_periods.prepare(session, ctx, period)


@router.post("/tax/periods/{period}/check")
def tax_check(period: str, session: SessionDep, ctx: ContextDep) -> dict:
    return tax_periods.check(session, ctx, period)


@router.post("/tax/periods/{period}/approve")
def tax_approve(period: str, session: SessionDep, ctx: ContextDep) -> dict:
    return tax_periods.approve(session, ctx, period)


@router.post("/tax/periods/{period}/reopen")
def tax_reopen(period: str, body: TaxReopenIn, session: SessionDep, ctx: ContextDep) -> dict:
    return tax_periods.reopen(session, ctx, period, body.reason)
