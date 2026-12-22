"""Manager dashboards."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter

from spa.api.deps import ContextDep, SessionDep
from spa.services import reports, revenue_reports

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/utilization")
def utilization(branch_id: str, start_day: date, end_day: date, session: SessionDep, ctx: ContextDep) -> dict:
    """Schedule fill rate per employee and per hour of day (find empty hours to fill)."""
    return reports.utilization(session, ctx, branch_id=branch_id, start_day=start_day, end_day=end_day)


@router.get("/kpi")
def kpi(branch_id: str, start_day: date, end_day: date, session: SessionDep, ctx: ContextDep) -> dict:
    """Revenue, completed services, returning customers, sales show-up rate, channels."""
    return reports.kpi(session, ctx, branch_id=branch_id, start_day=start_day, end_day=end_day)


@router.get("/ai-assistant")
def ai_assistant(branch_id: str, start_day: date, end_day: date, session: SessionDep, ctx: ContextDep) -> dict:
    """Chat assistant KPIs: conversations, handoffs by reason, first response time, bookings and revenue."""
    return reports.ai_assistant(session, ctx, branch_id=branch_id, start_day=start_day, end_day=end_day)


@router.get("/revenue")
def revenue(start_day: date, end_day: date, session: SessionDep, ctx: ContextDep, group: str = "day",
            branch_id: str | None = None) -> dict:
    """Revenue, discounts and money in per day or month (accounting)."""
    return revenue_reports.revenue(session, ctx, start_day=start_day, end_day=end_day, group=group, branch_id=branch_id)


@router.get("/revenue/employees")
def revenue_by_employee(start_day: date, end_day: date, session: SessionDep, ctx: ContextDep,
                        branch_id: str | None = None) -> dict:
    """Each employee's part of the revenue, per role."""
    return revenue_reports.by_employee(session, ctx, start_day=start_day, end_day=end_day, branch_id=branch_id)


@router.get("/revenue/services")
def revenue_by_service(start_day: date, end_day: date, session: SessionDep, ctx: ContextDep,
                       branch_id: str | None = None) -> dict:
    """Revenue per service: how many done, customers, list price, discount, revenue."""
    return revenue_reports.by_service(session, ctx, start_day=start_day, end_day=end_day, branch_id=branch_id)


@router.get("/revenue/collaborators")
def revenue_by_collaborator(start_day: date, end_day: date, session: SessionDep, ctx: ContextDep,
                            branch_id: str | None = None) -> dict:
    """Revenue of the customers each CTV brought."""
    return revenue_reports.by_collaborator(session, ctx, start_day=start_day, end_day=end_day, branch_id=branch_id)
