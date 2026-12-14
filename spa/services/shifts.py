"""Work shifts. A shift is what makes an employee bookable."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import Attendance, Booking, Employee, Shift
from spa.models.booking import ACTIVE_STATUSES
from spa.services import leave
from spa.tenancy import EVERYONE, MANAGERS, TenantContext, load_branch

MAX_SHIFT_HOURS = 16


def _overlapping_shift(session: Session, employee_id: str, start: datetime, end: datetime, exclude_id: str | None = None) -> Shift | None:
    query = select(Shift).where(
        Shift.employee_id == employee_id,
        Shift.status == "planned",
        Shift.start_at < end,
        Shift.end_at > start,
    )
    if exclude_id:
        query = query.where(Shift.id != exclude_id)
    return session.execute(query.limit(1)).scalar_one_or_none()


def create_shifts(session: Session, ctx: TenantContext, items: list[dict]) -> list[Shift]:
    """Create several shifts atomically: all are saved or none are."""
    ctx.require_settings_editor()
    created: list[Shift] = []
    for index, item in enumerate(items):
        employee = session.get(Employee, item["employee_id"])
        if employee is None or employee.organization_id != ctx.organization_id or not employee.is_active:
            session.rollback()
            raise NotFound("Employee not found", details={"index": index})
        load_branch(session, ctx, employee.branch_id)
        start = timeutil.require_aware(item["start_at"], "start_at")
        end = timeutil.require_aware(item["end_at"], "end_at")
        if end <= start or (end - start).total_seconds() > MAX_SHIFT_HOURS * 3600:
            session.rollback()
            raise InvalidRequest(f"Shift must end after it starts and last at most {MAX_SHIFT_HOURS} hours", details={"index": index})
        if _overlapping_shift(session, employee.id, start, end) is not None:
            session.rollback()
            raise Conflict("Shift overlaps another shift of this employee", code="shift_overlap", details={"index": index})
        branch = load_branch(session, ctx, employee.branch_id)
        local_day = start.astimezone(timeutil.zone(branch.timezone)).date()
        if leave.on_leave(session, employee.id, local_day):
            session.rollback()
            raise Conflict("Employee is on approved leave that day", code="employee_on_leave",
                           details={"index": index, "day": local_day.isoformat()})
        shift = Shift(
            organization_id=ctx.organization_id,
            branch_id=employee.branch_id,
            employee_id=employee.id,
            start_at=start,
            end_at=end,
            note=item.get("note"),
        )
        session.add(shift)
        session.flush()
        created.append(shift)
    session.commit()
    return created


def cancel_shift(session: Session, ctx: TenantContext, shift_id: str) -> Shift:
    """Cancel a planned shift.

    Refused while active bookings sit inside it (move them first), and once the shift
    has ended or someone checked in for it: it is then attendance history.
    """
    ctx.require_settings_editor()
    shift = session.get(Shift, shift_id)
    if shift is None or shift.organization_id != ctx.organization_id:
        raise NotFound("Shift not found")
    ctx.check_branch(shift.branch_id)
    if shift.status != "planned":
        raise Conflict("Shift is not planned", code="invalid_transition")
    if shift.end_at <= timeutil.now():
        raise Conflict("Shift has already ended", code="shift_ended")
    if session.execute(select(Attendance.id).where(Attendance.shift_id == shift.id).limit(1)).first():
        raise Conflict("Someone already checked in for this shift", code="shift_already_attended")
    bookings = session.execute(
        select(Booking.id).where(
            Booking.employee_id == shift.employee_id,
            Booking.status.in_(ACTIVE_STATUSES),
            Booking.start_at < shift.end_at,
            Booking.end_at > shift.start_at,
        )
    ).scalars().all()
    if bookings:
        raise Conflict(
            "Shift has active bookings; reschedule or cancel them first",
            code="shift_has_bookings",
            details={"booking_ids": list(bookings)},
        )
    shift.status = "cancelled"
    session.commit()
    return shift


def list_shifts(
    session: Session,
    ctx: TenantContext,
    *,
    branch_id: str,
    start_day: date,
    end_day: date,
    employee_id: str | None = None,
) -> list[Shift]:
    ctx.require(*EVERYONE)
    branch = load_branch(session, ctx, branch_id)
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
    query = select(Shift).where(
        Shift.organization_id == ctx.organization_id,
        Shift.branch_id == branch_id,
        Shift.status == "planned",
        Shift.start_at < end,
        Shift.end_at > start,
    )
    if employee_id:
        query = query.where(Shift.employee_id == employee_id)
    return list(session.execute(query.order_by(Shift.start_at)).scalars())
