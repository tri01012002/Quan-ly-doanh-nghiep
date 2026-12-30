"""Check-in / check-out against planned shifts, with late and early-leave tracking."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import Attendance, Branch, Employee, Shift
from spa.services import leave, permissions
from spa.tenancy import TenantContext, load_branch

# A check-in may match a shift starting up to this long after it (arriving early).
EARLY_ARRIVAL_WINDOW = timedelta(hours=2)
# The longest a check-in stays open. An older one is a forgotten check-out: it is reported as missing and
# neither blocks the next check-in nor gets closed by it (that would count a day and a night as worked).
MAX_SESSION = timedelta(hours=16)


def _minutes(delta: timedelta) -> int:
    return max(0, int(delta.total_seconds() // 60))


def late_minutes(shift_start: datetime, check_in: datetime, grace: int) -> int:
    """Minutes late, counted from the shift start, once past the grace period."""
    late = _minutes(check_in - shift_start)
    return late if late > grace else 0


def early_leave_minutes(shift_end: datetime, check_out: datetime, grace: int) -> int:
    early = _minutes(shift_end - check_out)
    return early if early > grace else 0


def _resolve_employee(session: Session, ctx: TenantContext, employee_id: str | None, method: str) -> Employee:
    """Staff check themselves in; managers may record for anyone (method 'manual')."""
    if employee_id is None or employee_id == ctx.employee_id:
        if ctx.employee_id is None:
            raise InvalidRequest("Your account is not linked to an employee record", code="no_employee_link")
        employee_id = ctx.employee_id
        permissions.require(session, ctx, "attendance.self")
        if method == "manual" and ctx.role != "owner":
            raise Forbidden("Nobody records their own attendance by hand", code="own_attendance")
    else:
        ctx = permissions.require(session, ctx, "attendance.manual")
        reach = permissions.people(session, ctx, "attendance")
        if not reach.everyone and employee_id not in reach.employee_ids:
            raise NotFound("Employee not found")
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id or not employee.is_active:
        raise NotFound("Employee not found")
    ctx.check_branch(employee.branch_id)
    return employee


def _matching_shift(session: Session, employee_id: str, at: datetime) -> Shift | None:
    """The planned shift this check-in belongs to: in progress, or starting soon."""
    return session.execute(
        select(Shift)
        .where(
            Shift.employee_id == employee_id,
            Shift.status == "planned",
            Shift.start_at <= at + EARLY_ARRIVAL_WINDOW,
            Shift.end_at > at,
        )
        .order_by(Shift.start_at)
        .limit(1)
    ).scalar_one_or_none()


def open_record(session: Session, employee_id: str, at: datetime) -> Attendance | None:
    """The check-in still waiting for its check-out at ``at``: the latest one in the MAX_SESSION before it."""
    return session.execute(
        select(Attendance)
        .where(Attendance.employee_id == employee_id, Attendance.check_out_at.is_(None),
               Attendance.check_in_at <= at, Attendance.check_in_at > at - MAX_SESSION)
        .order_by(Attendance.check_in_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def shift_for_check_in(session: Session, employee_id: str, at: datetime) -> Shift | None:
    """The planned shift a check-in at ``at`` counts for, unless that shift already has its record."""
    shift = _matching_shift(session, employee_id, at)
    if shift is None:
        return None
    taken = session.execute(select(Attendance.id).where(Attendance.shift_id == shift.id)).scalar_one_or_none()
    return None if taken else shift


def close_record(session: Session, record: Attendance, at: datetime) -> None:
    record.check_out_at = at
    if record.shift_id:
        shift = session.get(Shift, record.shift_id)
        record.early_leave_minutes = early_leave_minutes(shift.end_at, at, settings.ATTENDANCE_GRACE_MINUTES)


def ensure_payroll_open(session: Session, employee: Employee, at: datetime) -> None:
    """A closed payslip and the timesheet count the same days: nothing is added to a closed month by hand."""
    from spa.models import PayrollPeriod  # noqa: PLC0415

    branch = session.get(Branch, employee.branch_id)
    month = at.astimezone(timeutil.zone(branch.timezone)).strftime("%Y-%m")
    if session.execute(select(PayrollPeriod.id).where(PayrollPeriod.branch_id == branch.id,
                                                      PayrollPeriod.month == month)).first():
        raise Conflict("This month's payroll is closed: the owner reopens it first", code="payroll_month_closed",
                       details={"month": month})


def _check_overlap(session: Session, employee_id: str, start: datetime, end: datetime | None = None, *,
                   skip: str | None = None) -> None:
    """The same hours are not recorded (and paid) twice. Without ``end``: the moment ``start``."""
    query = select(Attendance.id).where(Attendance.employee_id == employee_id, Attendance.check_out_at > start,
                                        Attendance.check_in_at < end if end else Attendance.check_in_at <= start)
    if skip:
        query = query.where(Attendance.id != skip)
    if session.execute(query.limit(1)).first():
        raise Conflict("Giờ này trùng với một lần chấm công đã có", code="attendance_overlap")


def check_in(
    session: Session,
    ctx: TenantContext,
    *,
    employee_id: str | None = None,
    method: str = "app",
    at: datetime | None = None,
    note: str | None = None,
) -> Attendance:
    employee = _resolve_employee(session, ctx, employee_id, method)
    now = timeutil.now()
    if at is not None and not (ctx.role == "owner" or (
            employee.id != ctx.employee_id and permissions.has(session, ctx, "attendance.manual"))):
        raise Forbidden("You cannot record a past time", code="own_attendance")
    at = timeutil.require_aware(at, "at") if at else now
    if at > now + timedelta(minutes=1):
        raise InvalidRequest("Check-in time is in the future")
    if at < now - timedelta(minutes=1):
        ensure_payroll_open(session, employee, at)
        _check_overlap(session, employee.id, at)
    current = open_record(session, employee.id, at)
    if current is not None:
        raise Conflict("Already checked in; check out first", code="already_checked_in",
                       details={"attendance_id": current.id})
    shift = _matching_shift(session, employee.id, at)
    if shift is not None:
        already = session.execute(select(Attendance.id).where(Attendance.shift_id == shift.id)).scalar_one_or_none()
        if already is not None:
            raise Conflict("This shift already has an attendance record", code="shift_already_attended")
    record = Attendance(
        organization_id=ctx.organization_id,
        employee_id=employee.id,
        shift_id=shift.id if shift else None,
        check_in_at=at,
        method=method,
        late_minutes=late_minutes(shift.start_at, at, settings.ATTENDANCE_GRACE_MINUTES) if shift else 0,
        recorded_by_user_id=ctx.user_id,
        note=note,
    )
    session.add(record)
    session.commit()
    return record


def check_out(
    session: Session,
    ctx: TenantContext,
    *,
    employee_id: str | None = None,
    method: str = "app",
    at: datetime | None = None,
) -> Attendance:
    employee = _resolve_employee(session, ctx, employee_id, method)
    now = timeutil.now()
    if at is not None and not (ctx.role == "owner" or (
            employee.id != ctx.employee_id and permissions.has(session, ctx, "attendance.manual"))):
        raise Forbidden("You cannot record a past time", code="own_attendance")
    at = timeutil.require_aware(at, "at") if at else now
    record = open_record(session, employee.id, at)
    if record is None:
        raise Conflict("Not checked in", code="not_checked_in")
    if at <= record.check_in_at:
        raise InvalidRequest("Check-out must be after check-in")
    if at > now + timedelta(minutes=1):
        raise InvalidRequest("Check-out time is in the future")
    if at < now - timedelta(minutes=1):
        ensure_payroll_open(session, employee, record.check_in_at)
    _check_overlap(session, employee.id, record.check_in_at, at, skip=record.id)
    close_record(session, record, at)
    session.commit()
    return record


def _checkout_deadline(record: Attendance, shifts: list[Shift]) -> datetime:
    """When a missing check-out becomes a problem: shift end, or MAX_SESSION after an off-shift check-in."""
    shift_end = next((s.end_at for s in shifts if s.id == record.shift_id), None)
    return shift_end or record.check_in_at + MAX_SESSION


def summary(session: Session, ctx: TenantContext, *, branch_id: str, start_day: date, end_day: date) -> list[dict]:
    """Per-employee attendance for a period: late, early leave, absent, missing check-out."""
    ctx = permissions.require(session, ctx, "attendance.view")
    reach = permissions.people(session, ctx, "attendance")
    branch = load_branch(session, ctx, branch_id)
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
    now = timeutil.now()
    employees = session.execute(
        select(Employee).where(Employee.organization_id == ctx.organization_id, Employee.branch_id == branch_id,
                               reach.where(Employee.id))
        .order_by(Employee.full_name)
    ).scalars().all()
    shifts = session.execute(
        select(Shift).where(Shift.employee_id.in_([e.id for e in employees]), Shift.status == "planned",
                            Shift.start_at >= start, Shift.start_at < end)
    ).scalars().all()
    records = session.execute(
        select(Attendance).join(Employee, Employee.id == Attendance.employee_id)
        .where(Employee.branch_id == branch_id, Attendance.check_in_at >= start - EARLY_ARRIVAL_WINDOW,
               Attendance.check_in_at < end)
    ).scalars().all()
    attended_shift_ids = {r.shift_id for r in records if r.shift_id}
    leave_days = leave.approved_days(session, branch_id, start_day, end_day)
    half_days = leave.approved_halves(session, branch_id, start_day, end_day)

    rows = []
    for employee in employees:
        own_shifts = [s for s in shifts if s.employee_id == employee.id]
        own_records = [r for r in records if r.employee_id == employee.id and start <= r.check_in_at < end]
        finished = [s for s in own_shifts if s.end_at <= now]
        worked = sum(
            _minutes(r.check_out_at - r.check_in_at) for r in own_records if r.check_out_at is not None
        )
        rows.append({
            "employee_id": employee.id,
            "full_name": employee.full_name,
            "department": employee.department,
            "planned_shifts": len(own_shifts),
            "attended_shifts": sum(1 for s in own_shifts if s.id in attended_shift_ids),
            "absent_shifts": sum(1 for s in finished if s.id not in attended_shift_ids),
            "late_count": sum(1 for r in own_records if r.late_minutes > 0),
            "late_minutes": sum(r.late_minutes for r in own_records),
            "early_leave_count": sum(1 for r in own_records if r.early_leave_minutes > 0),
            "early_leave_minutes": sum(r.early_leave_minutes for r in own_records),
            "missing_checkout": sum(
                1 for r in own_records
                if r.check_out_at is None and _checkout_deadline(r, own_shifts) <= now
            ),
            "off_shift_checkins": sum(1 for r in own_records if r.shift_id is None),
            "worked_minutes": worked,
            "leave_days": len(leave_days.get(employee.id, {}))
            + sum(len(parts) for parts in half_days.get(employee.id, {}).values()) / 2,
        })
    return rows
