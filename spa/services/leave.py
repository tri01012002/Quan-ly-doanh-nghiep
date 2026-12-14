"""Leave requests: staff ask for whole days off, a manager approves or rejects.

Approving takes the employee off the schedule: their shifts on those days are cancelled (so the booking
engine and the AI can't book them) and remembered on the leave, so withdrawing a leave that hasn't
started puts them back. Approval is refused while customers are booked with them on those days (move
the bookings first) or when they already clocked in on one of the days (they worked it).

Annual leave follows the Labour Code 2019: a yearly allowance (12 days by default, set per employee),
plus one day for every full 5 years of service (art. 114), pro rata to the months worked in the year
they were hired (art. 113.2). Days are calendar days of the request, counted in the year it starts.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import Attendance, Booking, Customer, Employee, LeaveRequest, Service, Shift, User
from spa.models.booking import ACTIVE_STATUSES
from spa.models.hr import LEAVE_TYPES
from spa.tenancy import EVERYONE, MANAGERS, TenantContext, load_branch

MAX_DAYS = 60
# Sick leave is often recorded after the fact; further back than this is history, not a request.
MAX_DAYS_BACK = 31
MAX_DAYS_AHEAD = 366
OPEN = ("pending", "approved")


def count_days(start_day: date, end_day: date) -> int:
    return (end_day - start_day).days + 1


def allowance(employee: Employee, year: int) -> int:
    """Paid annual leave days for this year (before what is used)."""
    base = employee.annual_leave_days
    hired = employee.hired_on
    if hired is None:
        return base
    if hired.year > year:
        return 0
    if hired.year == year:
        months = 12 - hired.month + 1
        return (base * months + 6) // 12
    # Full years of service reached during this year (the anniversary falls inside it).
    return base + (year - hired.year) // 5


def _employee(session: Session, ctx: TenantContext, employee_id: str) -> Employee:
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id:
        raise NotFound("Employee not found")
    return employee


def _check_access(ctx: TenantContext, employee: Employee) -> None:
    """Managers act for anyone in their branch; everyone else only for themselves."""
    if ctx.is_manager:
        ctx.check_branch(employee.branch_id)
    elif employee.id != ctx.employee_id:
        raise Forbidden("You can only see and change your own leave", code="not_own_leave")


def _load(session: Session, ctx: TenantContext, request_id: str) -> LeaveRequest:
    request = session.get(LeaveRequest, request_id)
    if request is None or request.organization_id != ctx.organization_id:
        raise NotFound("Leave request not found")
    return request


def _decider(ctx: TenantContext, request: LeaveRequest) -> None:
    ctx.require(*MANAGERS)
    ctx.check_branch(request.branch_id)
    if request.employee_id == ctx.employee_id and ctx.role != "owner":
        raise Forbidden("Another manager or the owner decides your own leave", code="own_leave")


def _annual_taken(session: Session, employee_id: str, year: int, *, exclude_id: str | None = None) -> tuple[int, int]:
    """(approved, pending) annual-leave days starting in this year."""
    rows = session.execute(
        select(LeaveRequest.id, LeaveRequest.status, LeaveRequest.days).where(
            LeaveRequest.employee_id == employee_id, LeaveRequest.leave_type == "annual",
            LeaveRequest.status.in_(OPEN),
            LeaveRequest.start_day >= date(year, 1, 1), LeaveRequest.start_day <= date(year, 12, 31))
    ).all()
    approved = sum(d for i, s, d in rows if s == "approved" and i != exclude_id)
    pending = sum(d for i, s, d in rows if s == "pending" and i != exclude_id)
    return approved, pending


def balance(session: Session, employee: Employee, year: int) -> dict:
    approved, pending = _annual_taken(session, employee.id, year)
    total = allowance(employee, year)
    return {"allowance": total, "used": approved, "pending": pending, "remaining": total - approved - pending}


def _check_balance(session: Session, employee: Employee, request_start: date, days: int, exclude_id: str | None = None) -> None:
    year = request_start.year
    approved, pending = _annual_taken(session, employee.id, year, exclude_id=exclude_id)
    remaining = allowance(employee, year) - approved - pending
    if days > remaining:
        raise Conflict(
            "Not enough annual leave left; use unpaid leave for the rest",
            code="leave_balance_exceeded", details={"remaining": max(0, remaining), "year": year},
        )


def create_request(
    session: Session, ctx: TenantContext, *, employee_id: str | None, leave_type: str, start_day: date,
    end_day: date, reason: str | None = None,
) -> LeaveRequest:
    ctx.require(*EVERYONE)
    employee_id = employee_id or ctx.employee_id
    if employee_id is None:
        raise InvalidRequest("Your account is not linked to an employee record", code="no_employee_record")
    employee = _employee(session, ctx, employee_id)
    _check_access(ctx, employee)
    if not employee.is_active:
        raise InvalidRequest("Employee is inactive", code="employee_inactive")
    if leave_type not in LEAVE_TYPES:
        raise InvalidRequest(f"leave_type must be one of {LEAVE_TYPES}")
    if end_day < start_day:
        raise InvalidRequest("Leave must end on or after the day it starts", code="leave_dates")
    days = count_days(start_day, end_day)
    if days > MAX_DAYS:
        raise InvalidRequest(f"At most {MAX_DAYS} days per request", code="leave_too_long")
    branch = load_branch(session, ctx, employee.branch_id)
    today = timeutil.local_today(branch.timezone)
    if start_day < today - timedelta(days=MAX_DAYS_BACK) or start_day > today + timedelta(days=MAX_DAYS_AHEAD):
        raise InvalidRequest("Leave must start within a month back and a year ahead", code="leave_out_of_range")
    overlap = session.execute(
        select(LeaveRequest.id).where(
            LeaveRequest.employee_id == employee.id, LeaveRequest.status.in_(OPEN),
            LeaveRequest.start_day <= end_day, LeaveRequest.end_day >= start_day).limit(1)
    ).first()
    if overlap:
        raise Conflict("These days overlap another leave request", code="leave_overlap")
    if leave_type == "annual":
        _check_balance(session, employee, start_day, days)
    request = LeaveRequest(
        organization_id=ctx.organization_id, branch_id=employee.branch_id, employee_id=employee.id,
        leave_type=leave_type, start_day=start_day, end_day=end_day, days=days,
        reason=(reason or "").strip() or None, requested_by_user_id=ctx.user_id,
    )
    session.add(request)
    session.commit()
    return request


def approve(session: Session, ctx: TenantContext, request_id: str, *, note: str | None = None) -> dict:
    request = _load(session, ctx, request_id)
    _decider(ctx, request)
    if request.status != "pending":
        raise Conflict("Only a pending request can be approved", code="invalid_transition")
    employee = session.get(Employee, request.employee_id)
    branch = load_branch(session, ctx, request.branch_id)
    start, end = timeutil.range_bounds(request.start_day, request.end_day, branch.timezone)
    now = timeutil.now()

    booked = [
        b for b in session.execute(
            select(Booking).where(Booking.employee_id == employee.id, Booking.status.in_(ACTIVE_STATUSES),
                                  Booking.start_at < end, Booking.end_at > start).order_by(Booking.start_at)
        ).scalars()
        if not (b.status == "held" and b.hold_expires_at and b.hold_expires_at <= now)
    ]
    if booked:
        raise Conflict(
            "Customers are booked with this employee on those days; move or cancel the bookings first",
            code="leave_has_bookings",
            details={"bookings": [{
                "id": b.id, "start_at": b.start_at.isoformat(),
                "customer": (session.get(Customer, b.customer_id) or Customer(full_name="?")).full_name,
                "service": (session.get(Service, b.service_id) or Service(name="?")).name,
            } for b in booked]},
        )
    worked = session.execute(
        select(Attendance.check_in_at).where(Attendance.employee_id == employee.id,
                                             Attendance.check_in_at >= start, Attendance.check_in_at < end)
    ).scalars().all()
    if worked:
        tz = timeutil.zone(branch.timezone)
        raise Conflict(
            "The employee clocked in on one of these days; leave out the days they worked",
            code="leave_day_attended",
            details={"days": sorted({t.astimezone(tz).date().isoformat() for t in worked})},
        )
    if request.leave_type == "annual":
        _check_balance(session, employee, request.start_day, request.days, exclude_id=request.id)

    shifts = session.execute(
        select(Shift).where(Shift.employee_id == employee.id, Shift.status == "planned",
                            Shift.start_at >= start, Shift.start_at < end)
    ).scalars().all()
    for shift in shifts:
        shift.status = "cancelled"
        shift.leave_request_id = request.id
    request.status = "approved"
    request.decided_by_user_id = ctx.user_id
    request.decided_at = now
    request.decision_note = (note or "").strip() or None
    session.commit()
    return {"request": request, "cancelled_shifts": len(shifts)}


def reject(session: Session, ctx: TenantContext, request_id: str, *, note: str | None = None) -> LeaveRequest:
    request = _load(session, ctx, request_id)
    _decider(ctx, request)
    if request.status != "pending":
        raise Conflict("Only a pending request can be rejected", code="invalid_transition")
    request.status = "rejected"
    request.decided_by_user_id = ctx.user_id
    request.decided_at = timeutil.now()
    request.decision_note = (note or "").strip() or None
    session.commit()
    return request


def cancel(session: Session, ctx: TenantContext, request_id: str) -> dict:
    """Withdraw a request. Pending: the employee or a manager. Approved: a manager, before it starts;
    the shifts the approval cancelled go back on the schedule unless another shift took their place."""
    request = _load(session, ctx, request_id)
    employee = session.get(Employee, request.employee_id)
    _check_access(ctx, employee)
    restored = 0
    if request.status == "pending":
        pass
    elif request.status == "approved":
        _decider(ctx, request)
        branch = load_branch(session, ctx, request.branch_id)
        if request.start_day <= timeutil.local_today(branch.timezone):
            raise Conflict("This leave has already started", code="leave_started")
        for shift in session.execute(
            select(Shift).where(Shift.leave_request_id == request.id, Shift.status == "cancelled")
        ).scalars().all():
            shift.leave_request_id = None
            clash = session.execute(
                select(Shift.id).where(Shift.employee_id == shift.employee_id, Shift.status == "planned",
                                       Shift.start_at < shift.end_at, Shift.end_at > shift.start_at).limit(1)
            ).first()
            if not clash:
                shift.status = "planned"
                restored += 1
    else:
        raise Conflict("This request is already closed", code="invalid_transition")
    request.status = "cancelled"
    if request.decided_at is None:
        request.decided_at = timeutil.now()
        request.decided_by_user_id = ctx.user_id
    session.commit()
    return {"request": request, "restored_shifts": restored}


def on_leave(session: Session, employee_id: str, day: date) -> bool:
    return session.execute(
        select(LeaveRequest.id).where(LeaveRequest.employee_id == employee_id, LeaveRequest.status == "approved",
                                      LeaveRequest.start_day <= day, LeaveRequest.end_day >= day).limit(1)
    ).first() is not None


def approved_days(session: Session, branch_id: str, start_day: date, end_day: date) -> dict[str, dict[date, str]]:
    """employee_id -> {day: leave_type} for approved leave in the period."""
    out: dict[str, dict[date, str]] = defaultdict(dict)
    for r in session.execute(
        select(LeaveRequest).where(LeaveRequest.branch_id == branch_id, LeaveRequest.status == "approved",
                                   LeaveRequest.start_day <= end_day, LeaveRequest.end_day >= start_day)
    ).scalars():
        day = max(r.start_day, start_day)
        while day <= min(r.end_day, end_day):
            out[r.employee_id][day] = r.leave_type
            day += timedelta(days=1)
    return out


def request_out(session: Session, request: LeaveRequest) -> dict:
    employee = session.get(Employee, request.employee_id)
    decider = session.get(User, request.decided_by_user_id) if request.decided_by_user_id else None
    requester = session.get(User, request.requested_by_user_id) if request.requested_by_user_id else None
    return {
        "id": request.id,
        "employee_id": request.employee_id,
        "employee_name": employee.full_name if employee else "?",
        "department": employee.department if employee else None,
        "leave_type": request.leave_type,
        "start_day": request.start_day,
        "end_day": request.end_day,
        "days": request.days,
        "reason": request.reason,
        "status": request.status,
        "created_at": request.created_at,
        "requested_by": requester.full_name if requester else None,
        "requested_by_self": bool(employee and requester and employee.user_id == requester.id),
        "decided_by": decider.full_name if decider else None,
        "decided_at": request.decided_at,
        "decision_note": request.decision_note,
    }


def list_requests(session: Session, ctx: TenantContext, *, branch_id: str, year: int, status: str | None = None) -> list[dict]:
    """Requests touching this year, newest first. Staff see only their own."""
    ctx.require(*EVERYONE)
    load_branch(session, ctx, branch_id)
    query = select(LeaveRequest).where(
        LeaveRequest.organization_id == ctx.organization_id, LeaveRequest.branch_id == branch_id,
        LeaveRequest.start_day <= date(year, 12, 31), LeaveRequest.end_day >= date(year, 1, 1))
    if not ctx.is_manager:
        if ctx.employee_id is None:
            return []
        query = query.where(LeaveRequest.employee_id == ctx.employee_id)
    if status:
        query = query.where(LeaveRequest.status == status)
    rows = session.execute(query.order_by(LeaveRequest.start_day.desc(), LeaveRequest.created_at.desc())).scalars()
    return [request_out(session, r) for r in rows]


def balances(session: Session, ctx: TenantContext, *, branch_id: str, year: int) -> list[dict]:
    """Annual leave per employee for the year, plus other leave taken. Staff see only their own row."""
    ctx.require(*EVERYONE)
    load_branch(session, ctx, branch_id)
    query = select(Employee).where(Employee.organization_id == ctx.organization_id, Employee.branch_id == branch_id,
                                   Employee.is_active.is_(True))
    if not ctx.is_manager:
        if ctx.employee_id is None:
            return []
        query = query.where(Employee.id == ctx.employee_id)
    other: dict[tuple[str, str], int] = defaultdict(int)
    for employee_id, leave_type, days in session.execute(
        select(LeaveRequest.employee_id, LeaveRequest.leave_type, LeaveRequest.days).where(
            LeaveRequest.branch_id == branch_id, LeaveRequest.status == "approved",
            LeaveRequest.leave_type != "annual",
            LeaveRequest.start_day >= date(year, 1, 1), LeaveRequest.start_day <= date(year, 12, 31))
    ).all():
        other[(employee_id, leave_type)] += days
    rows = []
    for employee in session.execute(query.order_by(Employee.full_name)).scalars():
        rows.append({
            "employee_id": employee.id,
            "full_name": employee.full_name,
            "department": employee.department,
            "annual_leave_days": employee.annual_leave_days,
            "hired_on": employee.hired_on,
            **balance(session, employee, year),
            "sick": other[(employee.id, "sick")],
            "personal": other[(employee.id, "personal")],
            "unpaid": other[(employee.id, "unpaid")],
        })
    return rows
