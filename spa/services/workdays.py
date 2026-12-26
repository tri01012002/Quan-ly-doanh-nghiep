"""Công: the shifts of a whole and of half a day, and the standard workdays of a month.

A full month is the number of workdays the manager enters for the branch and month (WorkMonth); without one, the
general number of the payroll settings. Half a day worked (a planned morning or afternoon) counts half a công.
"""

from __future__ import annotations

from datetime import datetime, time

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest
from spa.models import PayrollPeriod, PayrollSetting, WorkMonth
from spa.services import audit, permissions
from spa.tenancy import TenantContext, load_branch

HOURS = {"full": (time(8, 0), time(17, 30)), "am": (time(8, 0), time(12, 0)), "pm": (time(13, 30), time(17, 30))}
WEEK_OFF_DAYS = 1  # a week has one day off, or two half days
DEFAULT_WORKDAYS = 26


def is_half(shifts: list[tuple[datetime, datetime]]) -> bool:
    """The day has a single planned shift (branch-local times) and it is a morning or an afternoon."""
    return len(shifts) == 1 and (shifts[0][0].time(), shifts[0][1].time()) in (HOURS["am"], HOURS["pm"])


def standard(session: Session, organization_id: str, branch_id: str, month: str) -> int:
    row = session.get(WorkMonth, (branch_id, month))
    if row is not None:
        return row.workdays
    return session.execute(select(PayrollSetting.standard_workdays).where(
        PayrollSetting.organization_id == organization_id)).scalar_one_or_none() or DEFAULT_WORKDAYS


def month_out(session: Session, ctx: TenantContext, branch_id: str, month: str) -> dict:
    closed = session.execute(select(PayrollPeriod.id).where(
        PayrollPeriod.branch_id == branch_id, PayrollPeriod.month == month)).first() is not None
    return {"month": month, "workdays": standard(session, ctx.organization_id, branch_id, month),
            "set_by_hand": session.get(WorkMonth, (branch_id, month)) is not None, "closed": closed,
            "can_set": not closed and permissions.has(session, ctx, "timesheet.standard")}


def set_month(session: Session, ctx: TenantContext, *, branch_id: str, month: str, workdays: int | None) -> dict:
    """The standard workdays of one month (None: back to the general number). Not once its payroll is closed."""
    from spa.services import commissions  # noqa: PLC0415

    ctx = permissions.require(session, ctx, "timesheet.standard")
    branch = load_branch(session, ctx, branch_id)
    commissions.parse_month(month)
    if workdays is not None and not 1 <= workdays <= 31:
        raise InvalidRequest("Workdays of a month are between 1 and 31", code="invalid_month_workdays")
    before = month_out(session, ctx, branch.id, month)
    if before["closed"]:
        raise Conflict("Payroll for this month is closed", code="payroll_month_closed", details={"month": month})
    row = session.get(WorkMonth, (branch.id, month))
    if workdays is None:
        if row is not None:
            session.delete(row)
    elif row is None:
        session.add(WorkMonth(branch_id=branch.id, month=month, organization_id=ctx.organization_id,
                              workdays=workdays, updated_by_user_id=ctx.user_id))
    else:
        row.workdays, row.updated_by_user_id, row.updated_at = workdays, ctx.user_id, timeutil.now()
    session.flush()
    after = month_out(session, ctx, branch.id, month)
    audit.note(session, ctx.organization_id, entity_type="timesheet", entity_id=branch.id, branch_id=branch.id,
               label=f"Số công chuẩn tháng {month[5:]}/{month[:4]}, {branch.name}",
               changes={"standard_workdays": [before["workdays"], after["workdays"]]})
    session.commit()
    return after
