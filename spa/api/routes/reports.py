"""Manager dashboards."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter

from spa.api.deps import ContextDep, SessionDep
from spa.services import reports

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
