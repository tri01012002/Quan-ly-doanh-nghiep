"""Shifts and attendance (check-in / check-out)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query, Request, status

from spa.api.deps import ContextDep, SessionDep, client_ip
from spa.schemas.api import AttendanceIn, AttendanceOut, ShiftBatchIn, ShiftOut
from spa.services import attendance, shifts, staff_app

router = APIRouter(tags=["shifts & attendance"])


@router.get("/shifts", response_model=list[ShiftOut])
def list_shifts(branch_id: str, start_day: date, end_day: date, session: SessionDep, ctx: ContextDep,
                employee_id: str | None = None, elsewhere: bool = False):
    return shifts.list_shifts(session, ctx, branch_id=branch_id, start_day=start_day, end_day=end_day,
                              employee_id=employee_id, elsewhere=elsewhere)


@router.get("/my-week")
def my_week(start_day: date, session: SessionDep, ctx: ContextDep, employee_id: str | None = None,
            days: int = Query(default=7, ge=1, le=31)) -> dict:
    """The signed-in employee's shifts, bookings and leave for the week (managers: anyone's)."""
    return shifts.week_of(session, ctx, start_day=start_day, days=days, employee_id=employee_id)


@router.get("/team-schedule")
def team_schedule(branch_id: str, start_day: date, session: SessionDep, ctx: ContextDep,
                  days: int = Query(default=7, ge=1, le=31)) -> dict:
    """Everyone's shifts, leave and bookings per day, in the past or to come (owner and managers)."""
    return shifts.team_schedule(session, ctx, branch_id=branch_id, start_day=start_day, days=days)


@router.post("/shifts", response_model=list[ShiftOut], status_code=status.HTTP_201_CREATED)
def create_shifts(body: ShiftBatchIn, session: SessionDep, ctx: ContextDep):
    """Create one or many shifts (e.g. a whole week). All or nothing."""
    return shifts.create_shifts(session, ctx, [s.model_dump() for s in body.shifts])


@router.post("/shifts/{shift_id}/cancel", response_model=ShiftOut)
def cancel_shift(shift_id: str, session: SessionDep, ctx: ContextDep):
    return shifts.cancel_shift(session, ctx, shift_id)


@router.post("/attendance/check-in", response_model=AttendanceOut, status_code=status.HTTP_201_CREATED)
def check_in(body: AttendanceIn, request: Request, session: SessionDep, ctx: ContextDep):
    staff_app.require_network(session, ctx, body.employee_id, body.method, client_ip(request))
    return attendance.check_in(session, ctx, employee_id=body.employee_id, method=body.method, at=body.at,
                               note=body.note)


@router.post("/attendance/check-out", response_model=AttendanceOut)
def check_out(body: AttendanceIn, request: Request, session: SessionDep, ctx: ContextDep):
    staff_app.require_network(session, ctx, body.employee_id, body.method, client_ip(request))
    return attendance.check_out(session, ctx, employee_id=body.employee_id, method=body.method, at=body.at)


@router.get("/attendance/summary")
def attendance_summary(branch_id: str, start_day: date, end_day: date, session: SessionDep, ctx: ContextDep) -> list[dict]:
    """Late arrivals, early leaves, absences and missing check-outs per employee."""
    return attendance.summary(session, ctx, branch_id=branch_id, start_day=start_day, end_day=end_day)
