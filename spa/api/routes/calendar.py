"""Day calendar for the management UI."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter

from spa.api.deps import ContextDep, SessionDep
from spa.services import calendar, guard

router = APIRouter(prefix="/calendar", tags=["calendar"])


@router.get("/day")
def day_view(branch_id: str, day: date, session: SessionDep, ctx: ContextDep) -> dict:
    """Employees (columns), their shifts and the day's bookings with customer and service names."""
    return guard.hide(session, ctx, calendar.day_view(session, ctx, branch_id=branch_id, day=day))
