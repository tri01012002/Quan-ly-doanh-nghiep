"""Tax figures of a period, approved in three steps by different people, then frozen (TC-003-03).

prepare (kế toán lập) -> check (người khác kiểm tra) -> approve (người thứ ba duyệt). Nobody checks or approves
figures they prepared or checked themselves. Approved figures are a snapshot: preparing them again is refused and
logged, the sync holds back changes to transactions of that period (see accounting), and the page shows how the
live figures now differ, without touching the snapshot. Only the owner reopens a period, with a reason.

The CRM prepares figures only: it does not sign or file the tax return. The accountant declares with their own
tools (HTKK / thuế điện tử) and their own digital signature.
"""

from __future__ import annotations

import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.models import TaxPeriod, TaxPeriodEvent, User
from spa.services import permissions, tax
from spa.tenancy import TenantContext

PREPARERS = ("owner", "accountant")
CHECKERS = ("owner", "manager", "accountant")
APPROVERS = ("owner", "accountant")
FIGURES = ("taxable_revenue_vnd", "exempt_revenue_vnd", "output_vat_vnd", "input_vat_vnd", "deductible_input_vat_vnd",
           "vat_payable_vnd", "vat_carried_forward_vnd", "invoices")
FIGURE_LABELS = {"taxable_revenue_vnd": "Doanh thu chịu thuế", "exempt_revenue_vnd": "Doanh thu không chịu thuế",
                 "output_vat_vnd": "Thuế GTGT đầu ra", "input_vat_vnd": "Thuế GTGT đầu vào",
                 "deductible_input_vat_vnd": "Đầu vào được khấu trừ", "vat_payable_vnd": "Thuế GTGT phải nộp",
                 "vat_carried_forward_vnd": "Còn được khấu trừ chuyển kỳ sau", "invoices": "Số hóa đơn"}
ACTION_LABELS = {"prepare": "Lập số liệu", "check": "Kiểm tra", "approve": "Duyệt", "reopen": "Mở lại",
                 "edit_refused": "Bị chặn: sửa số đã duyệt", "self_check_refused": "Bị chặn: tự kiểm tra số mình lập",
                 "self_approval_refused": "Bị chặn: tự duyệt"}
FILING_NOTE = ("Hệ thống chỉ chuẩn bị số liệu: không ký số và không gửi tờ khai thuế. Kế toán kê khai bằng HTKK / "
               "thuế điện tử với chữ ký số của công ty.")


def _period(session: Session, ctx: TenantContext, period: str, *, create: bool = True) -> TaxPeriod | None:
    tax.parse_period(period)  # validates the format
    row = session.execute(select(TaxPeriod).where(
        TaxPeriod.organization_id == ctx.organization_id, TaxPeriod.period == period)).scalar_one_or_none()
    if row is None and create:
        row = TaxPeriod(organization_id=ctx.organization_id, period=period, status="draft")
        session.add(row)
        session.flush()
    return row


def _log(session: Session, row: TaxPeriod, ctx: TenantContext, action: str, reason: str | None = None) -> None:
    seq = session.execute(select(func.count()).select_from(TaxPeriodEvent).where(
        TaxPeriodEvent.tax_period_id == row.id)).scalar_one() + 1
    session.add(TaxPeriodEvent(tax_period_id=row.id, seq=seq, action=action, user_id=ctx.user_id, reason=reason, at=timeutil.now()))


def _refuse(session: Session, row: TaxPeriod, ctx: TenantContext, action: str, exc: Exception) -> None:
    """Keep a trace of the refused attempt, then refuse."""
    _log(session, row, ctx, action, str(exc)[:500])
    row.updated_at = timeutil.now()
    session.commit()
    raise exc


def _snapshot(session: Session, ctx: TenantContext, period: str) -> dict:
    live = tax.vat(session, ctx, period)
    return {k: live[k] for k in FIGURES}


def _name(session: Session, user_id: str | None) -> str | None:
    if user_id is None:
        return None
    user = session.get(User, user_id)
    return user.full_name if user else None


def period_out(session: Session, ctx: TenantContext, period: str) -> dict:
    tax.parse_period(period)
    live = _snapshot(session, ctx, period)
    row = _period(session, ctx, period, create=False)
    snapshot = json.loads(row.figures_json) if row and row.figures_json else None
    differences = []
    if snapshot:
        for key in FIGURES:
            if snapshot.get(key) != live.get(key):
                differences.append({"field": key, "label": FIGURE_LABELS[key], "approved": snapshot.get(key),
                                    "live": live.get(key)})
    events = []
    if row is not None:
        for e in session.execute(select(TaxPeriodEvent).where(TaxPeriodEvent.tax_period_id == row.id)
                                 .order_by(TaxPeriodEvent.seq)).scalars():
            events.append({"action": e.action, "label": ACTION_LABELS.get(e.action, e.action), "by": _name(session, e.user_id),
                           "user_id": e.user_id, "reason": e.reason, "at": e.at})
    status = row.status if row else "draft"
    return {
        "period": period, "status": status, "figures": snapshot, "live": live, "differences": differences,
        "labels": FIGURE_LABELS, "events": events, "filing_note": FILING_NOTE,
        "prepared": {"by": _name(session, row.prepared_by_user_id), "at": row.prepared_at} if row and row.prepared_at else None,
        "checked": {"by": _name(session, row.checked_by_user_id), "at": row.checked_at} if row and row.checked_at else None,
        "approved": {"by": _name(session, row.approved_by_user_id), "at": row.approved_at} if row and row.approved_at else None,
        "can": {
            "prepare": permissions.has(session, ctx, "tax.prepare") and status in ("draft", "prepared"),
            "check": permissions.has(session, ctx, "tax.check") and status == "prepared" and row.prepared_by_user_id != ctx.user_id,
            "approve": permissions.has(session, ctx, "tax.approve") and status == "checked"
            and ctx.user_id not in (row.prepared_by_user_id, row.checked_by_user_id),
            "reopen": permissions.has(session, ctx, "tax.reopen") and status != "draft",
        },
    }


def get(session: Session, ctx: TenantContext, period: str) -> dict:
    tax._branches(session, ctx)
    return period_out(session, ctx, period)


def prepare(session: Session, ctx: TenantContext, period: str) -> dict:
    ctx = permissions.require(session, ctx, "tax.prepare")
    tax._branches(session, ctx)  # the whole company: refused before anything changes
    row = _period(session, ctx, period)
    if row.status == "approved":
        _refuse(session, row, ctx, "edit_refused",
                Conflict("These figures were approved: the owner reopens the period first", code="tax_period_approved"))
    if row.status == "checked":
        _refuse(session, row, ctx, "edit_refused",
                Conflict("Already checked: reopen before preparing again", code="tax_period_checked"))
    row.figures_json = json.dumps(_snapshot(session, ctx, period))
    row.status = "prepared"
    row.prepared_by_user_id, row.prepared_at = ctx.user_id, timeutil.now()
    row.checked_by_user_id = row.checked_at = row.approved_by_user_id = row.approved_at = None
    row.updated_at = timeutil.now()
    _log(session, row, ctx, "prepare")
    session.commit()
    return period_out(session, ctx, period)


def check(session: Session, ctx: TenantContext, period: str) -> dict:
    ctx = permissions.require(session, ctx, "tax.check")
    tax._branches(session, ctx)  # the whole company: refused before anything changes
    row = _period(session, ctx, period)
    if row.status != "prepared":
        raise Conflict("Only prepared figures are checked", code="tax_period_not_prepared")
    if row.prepared_by_user_id == ctx.user_id:
        _refuse(session, row, ctx, "self_check_refused",
                Forbidden("Someone else checks the figures you prepared", code="tax_self_check"))
    row.status = "checked"
    row.checked_by_user_id, row.checked_at = ctx.user_id, timeutil.now()
    row.updated_at = timeutil.now()
    _log(session, row, ctx, "check")
    session.commit()
    return period_out(session, ctx, period)


def approve(session: Session, ctx: TenantContext, period: str) -> dict:
    ctx = permissions.require(session, ctx, "tax.approve")
    tax._branches(session, ctx)  # the whole company: refused before anything changes
    row = _period(session, ctx, period)
    if row.status != "checked":
        raise Conflict("Figures are approved once checked", code="tax_period_not_checked")
    if ctx.user_id in (row.prepared_by_user_id, row.checked_by_user_id):
        _refuse(session, row, ctx, "self_approval_refused",
                Forbidden("A third person approves: not who prepared or checked", code="tax_self_approval"))
    row.status = "approved"
    row.approved_by_user_id, row.approved_at = ctx.user_id, timeutil.now()
    row.updated_at = timeutil.now()
    _log(session, row, ctx, "approve")
    session.commit()
    return period_out(session, ctx, period)


def reopen(session: Session, ctx: TenantContext, period: str, reason: str | None) -> dict:
    ctx = permissions.require(session, ctx, "tax.reopen")
    tax._branches(session, ctx)
    reason = (reason or "").strip()[:500]
    if not reason:
        raise InvalidRequest("Say why the period is reopened", code="tax_reopen_reason_required")
    row = _period(session, ctx, period)
    if row.status == "draft":
        raise Conflict("Nothing to reopen", code="tax_period_open")
    row.status = "draft"
    row.updated_at = timeutil.now()
    _log(session, row, ctx, "reopen", reason)
    session.commit()
    return period_out(session, ctx, period)

