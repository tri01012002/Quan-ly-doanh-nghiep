"""Commission rates and monthly statements."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Request, Response, status

from spa.api.deps import ContextDep, ExportReason, SessionDep, client_ip
from spa.schemas.api import (
    CollaboratorActiveIn,
    CollaboratorCreateIn,
    CollaboratorRateIn,
    CollaboratorUpdateIn,
    CommissionAdjustmentIn,
    CommissionGroupIn,
    CommissionMonthIn,
    CommissionPayoutIn,
    CommissionRuleIn,
    CommissionRuleOut,
    CommissionSettingsIn,
    TimesheetDayIn,
    VoidIn,
)
from spa.services import collaborators, commissions, guard, timesheet

router = APIRouter(tags=["commission"])


@router.get("/commission-rules", response_model=list[CommissionRuleOut])
def list_rules(session: SessionDep, ctx: ContextDep):
    """All rates. No service and no employee: the spa-wide default for that role."""
    return commissions.list_rules(session, ctx)


@router.put("/commission-rules", response_model=CommissionRuleOut)
def set_rule(body: CommissionRuleIn, session: SessionDep, ctx: ContextDep):
    """Create or replace the rate for one scope: role, service or commission group, employee, staff status."""
    data = body.model_dump()
    return commissions.set_rule(session, ctx, **data)


@router.get("/commission-settings")
def get_settings(session: SessionDep, ctx: ContextDep) -> dict:
    """When commission is earned (on payment / when the service is done) and the commission groups in use."""
    return commissions.settings(session, ctx)


@router.put("/commission-settings")
def put_settings(body: CommissionSettingsIn, session: SessionDep, ctx: ContextDep) -> dict:
    return commissions.set_basis(session, ctx, body.basis)


@router.put("/services/{service_id}/commission-group")
def set_service_group(service_id: str, body: CommissionGroupIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Put a service in a commission group (its group rates apply), or take it out (none)."""
    return commissions.set_service_group(session, ctx, service_id, body.commission_group)


@router.delete("/commission-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(rule_id: str, session: SessionDep, ctx: ContextDep):
    commissions.delete_rule(session, ctx, rule_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/commissions")
def statement(branch_id: str, month: str, session: SessionDep, ctx: ContextDep, employee_id: str | None = None) -> dict:
    """A month's commission (``month`` like 2027-01). Staff other than owner, manager and accountant
    get only their own lines."""
    return commissions.statement(session, ctx, branch_id=branch_id, month=month, employee_id=employee_id)


@router.post("/commissions/close")
def close_month(body: CommissionMonthIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Freeze a finished month. Refused while any booking in it is still held, confirmed or checked in."""
    return commissions.close_month(session, ctx, branch_id=body.branch_id, month=body.month)


@router.post("/commissions/reopen")
def reopen_month(body: CommissionMonthIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Owner or chief accountant, with a reason: unfreeze a closed month; it is recalculated from current rates."""
    return commissions.reopen_month(session, ctx, branch_id=body.branch_id, month=body.month, reason=body.reason)


@router.post("/commissions/approve")
def approve_month(body: CommissionMonthIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Approve the month the accountant closed ("commissions.approve"; not by whoever closed it)."""
    return commissions.approve_month(session, ctx, branch_id=body.branch_id, month=body.month, note=body.reason)


@router.post("/commissions/return")
def return_month(body: CommissionMonthIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Send a closed month back to be checked again, with the reason."""
    return commissions.return_month(session, ctx, branch_id=body.branch_id, month=body.month, reason=body.reason)


@router.post("/commissions/payouts")
def record_payout(body: CommissionPayoutIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Pay (part of) someone's approved commission ("commissions.pay")."""
    return commissions.record_payout(session, ctx, **body.model_dump())


@router.post("/commissions/payouts/{payout_id}/void")
def void_payout(payout_id: str, body: VoidIn, session: SessionDep, ctx: ContextDep) -> dict:
    return commissions.void_payout(session, ctx, payout_id, body.reason)


@router.post("/commissions/adjustments")
def add_adjustment(body: CommissionAdjustmentIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Correct someone's commission of a month not closed, with the reason ("commissions.adjust")."""
    return commissions.add_adjustment(session, ctx, **body.model_dump())


@router.delete("/commissions/adjustments/{adjustment_id}")
def delete_adjustment(adjustment_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return commissions.delete_adjustment(session, ctx, adjustment_id)


@router.get("/commissions/summary")
def summary(branch_id: str, month: str, session: SessionDep, ctx: ContextDep) -> dict:
    """Bảng tổng hợp công và hoa hồng of the month, per staff member."""
    return commissions.summary(session, ctx, branch_id=branch_id, month=month)


@router.get("/commissions/by-service")
def by_service(branch_id: str, month: str, session: SessionDep, ctx: ContextDep) -> dict:
    return commissions.by_service(session, ctx, branch_id=branch_id, month=month)


@router.get("/commissions/by-month")
def by_month(branch_id: str, month: str, session: SessionDep, ctx: ContextDep, months: int = 6) -> dict:
    return commissions.by_month(session, ctx, branch_id=branch_id, month=month, months=months)


@router.get("/commissions/history")
def history(branch_id: str, session: SessionDep, ctx: ContextDep, limit: int = 200) -> list[dict]:
    """What changed in workdays and commission: corrections, closing, approval, payouts, who took part, rates."""
    return timesheet.history(session, ctx, branch_id=branch_id, limit=limit)


@router.get("/commissions/export.xlsx")
def export_xlsx(branch_id: str, month: str, request: Request, why: ExportReason, session: SessionDep, ctx: ContextDep) -> Response:
    """The month in Excel: summary, allocations, per service, timesheet, corrections, payouts."""
    body = commissions.export_xlsx(session, ctx, branch_id=branch_id, month=month)
    guard.log_export(session, ctx, f"Công và hoa hồng {month}", why, ip=client_ip(request))
    return Response(content=body,
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="cong-hoa-hong-{month}.xlsx"'})


@router.get("/timesheet")
def get_timesheet(branch_id: str, start_day: date, end_day: date, session: SessionDep, ctx: ContextDep) -> dict:
    """Bảng công: each staff member's days (check-ins, leave, holidays, absences, corrections) and totals."""
    return timesheet.sheet(session, ctx, branch_id=branch_id, start_day=start_day, end_day=end_day)


@router.get("/timesheet/period")
def timesheet_period(branch_id: str, start_day: date, end_day: date, session: SessionDep, ctx: ContextDep) -> dict:
    """Workdays over an accounting period (quarter, year, any range up to a year): totals and each month."""
    return timesheet.period_totals(session, ctx, branch_id=branch_id, start_day=start_day, end_day=end_day)


@router.put("/timesheet/day")
def set_timesheet_day(body: TimesheetDayIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Correct a day (code), or give it back to what the system records (no code); the reason is required."""
    return timesheet.set_day(session, ctx, **body.model_dump())


@router.get("/collaborators/overview")
def list_collaborators(branch_id: str, month: str, session: SessionDep, ctx: ContextDep) -> dict:
    """CTV of the branch: code, state, customers, the month's revenue and commission, earned / paid / owed."""
    return collaborators.list_collaborators(session, ctx, branch_id=branch_id, month=month)


@router.get("/collaborators/rates")
def collaborator_rates(session: SessionDep, ctx: ContextDep) -> dict:
    """The CTV rates: for every CTV and each CTV's own, with their versions."""
    return collaborators.rates(session, ctx)


@router.put("/collaborators/rates")
def set_collaborator_rate(body: CollaboratorRateIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Set a CTV rate (permission collaborators.manage or commissions.configure); logged in the history."""
    return collaborators.set_rate(session, ctx, **body.model_dump())


@router.delete("/collaborators/rates/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_collaborator_rate(rule_id: str, session: SessionDep, ctx: ContextDep):
    collaborators.delete_rate(session, ctx, rule_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/collaborators", status_code=status.HTTP_201_CREATED)
def create_collaborator(body: CollaboratorCreateIn, session: SessionDep, ctx: ContextDep) -> dict:
    return collaborators.create(session, ctx, **body.model_dump())


@router.get("/collaborators/{employee_id}")
def collaborator(employee_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return collaborators.detail(session, ctx, employee_id)


@router.patch("/collaborators/{employee_id}")
def update_collaborator(employee_id: str, body: CollaboratorUpdateIn, session: SessionDep, ctx: ContextDep) -> dict:
    return collaborators.update(session, ctx, employee_id, **body.model_dump(exclude_unset=True))


@router.post("/collaborators/{employee_id}/active")
def set_collaborator_active(employee_id: str, body: CollaboratorActiveIn, session: SessionDep,
                            ctx: ContextDep) -> dict:
    """Lock (no new customers on their code) or unlock a CTV; locking needs a reason."""
    return collaborators.set_active(session, ctx, employee_id, body.active, body.reason)


@router.get("/collaborators/{employee_id}/transactions")
def collaborator_transactions(employee_id: str, start_day: date, end_day: date, session: SessionDep,
                              ctx: ContextDep) -> dict:
    return collaborators.transactions(session, ctx, employee_id, start_day=start_day, end_day=end_day)
