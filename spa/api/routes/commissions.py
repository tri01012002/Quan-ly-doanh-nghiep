"""Commission rates and monthly statements."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import CommissionGroupIn, CommissionMonthIn, CommissionRuleIn, CommissionRuleOut, CommissionSettingsIn
from spa.services import commissions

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
    """Owner only: unfreeze a closed month; it is recalculated from current rates."""
    return commissions.reopen_month(session, ctx, branch_id=body.branch_id, month=body.month)
