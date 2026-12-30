"""Leave requests: whole days off, or half of one day. Staff write and send their own; managers may enter them for the
staff their data scope covers, and approve, refuse or send them back.

States: draft (not sent) -> pending -> approved | rejected | returned (to correct and send again); cancelled. While
draft, pending or returned the request can be corrected; once decided it is only cancelled or adjusted (cancelled and
asked again), and every step is kept in ``leave_events`` with what changed and who did it. Nobody decides their own
leave: a manager's goes to the owner. Days in a month whose payroll is closed are not touched.

Approving takes the employee off the schedule: their shifts on those days are cancelled (so the booking
engine and the AI can't book them) and remembered on the leave, so withdrawing a leave that hasn't
started puts them back; half a day off leaves the other half of the shift. Approval is refused while customers are
booked with them in that time (move the bookings first) or when they already clocked in then (they worked it).

Annual leave follows the Labour Code 2019: a yearly allowance (12 days by default, set per employee),
plus one day for every full 5 years of service (art. 114), pro rata to the months worked in the year
they were hired (art. 113.2). Days are calendar days of the request, counted in the year it starts.
"""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import (
    Attendance,
    Booking,
    Branch,
    Customer,
    Employee,
    LeaveEvent,
    LeaveFile,
    LeavePolicy,
    LeaveRequest,
    Membership,
    PayrollPeriod,
    Service,
    Shift,
    User,
)
from spa.models.booking import ACTIVE_STATUSES
from spa.models.hr import LEAVE_TYPES
from spa.services import booking_team, notifications, permissions
from spa.tenancy import TenantContext, load_branch

MAX_DAYS = 60
# Sick leave is often recorded after the fact; further back than this is history, not a request.
MAX_DAYS_BACK = 31
MAX_DAYS_AHEAD = 366
OPEN = ("pending", "approved")
EDITABLE = ("draft", "pending", "returned")
MAX_FILES = 5
FILE_TYPES = {"image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG", "image/webp": b"RIFF", "application/pdf": b"%PDF"}
TYPE_LABELS = {"annual": "Phép năm", "sick": "Nghỉ ốm", "personal": "Việc riêng có lương", "unpaid": "Không lương"}
PART_LABELS = {"am": "nghỉ buổi sáng", "pm": "nghỉ buổi chiều"}
STATUS_LABELS = {"draft": "Nháp", "pending": "Chờ duyệt", "returned": "Trả lại để sửa", "approved": "Đã duyệt",
                 "rejected": "Từ chối", "cancelled": "Đã hủy"}
FIELD_LABELS = {"leave_type": "Loại nghỉ", "start_day": "Từ ngày", "end_day": "Đến ngày", "day_part": "Buổi",
                "days": "Số ngày", "reason": "Lý do"}


def _n(days: float) -> float | int:
    return int(days) if days == int(days) else days


def count_days(start_day: date, end_day: date, day_part: str | None = None) -> float | int:
    return 0.5 if day_part else (end_day - start_day).days + 1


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


# --------------------------------------------------------------------------- who may


def _employee(session: Session, ctx: TenantContext, employee_id: str) -> Employee:
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id:
        raise NotFound("Employee not found")
    return employee


def _allowed(session: Session, ctx: TenantContext, employee: Employee, own: str, *staff: str) -> bool:
    """For one's own leave the permission ``own``; for someone else's one of ``staff`` and their being in scope."""
    if employee.id == ctx.employee_id:
        return permissions.has(session, ctx, own)
    return any(permissions.has(session, ctx, key) and permissions.people(
        session, ctx, "leave", permissions.PERMISSIONS[key].action).covers(employee.id, employee.branch_id) for key in staff)


def _check(session: Session, ctx: TenantContext, employee: Employee, own: str, *staff: str) -> None:
    if _allowed(session, ctx, employee, own, *staff):
        return
    if employee.id == ctx.employee_id:
        raise permissions.refuse(own)
    ctx.check_branch(employee.branch_id)
    raise Forbidden("You can only see and change your own leave", code="not_own_leave",
                    details={"permission": staff[0], "label": permissions.PERMISSIONS[staff[0]].label})


def _load(session: Session, ctx: TenantContext, request_id: str) -> tuple[LeaveRequest, Employee]:
    request = session.get(LeaveRequest, request_id)
    if request is None or request.organization_id != ctx.organization_id:
        raise NotFound("Leave request not found")
    return request, session.get(Employee, request.employee_id)


def _only_owner_decides(session: Session, employee: Employee) -> bool:
    """Leave of a manager (or of the owner) is not decided by another manager."""
    return employee.user_id is not None and session.execute(select(Membership.id).where(
        Membership.organization_id == employee.organization_id, Membership.user_id == employee.user_id,
        Membership.role.in_(("owner", "manager")))).first() is not None


def _why_not_decide(session: Session, ctx: TenantContext, request: LeaveRequest, employee: Employee,
                    key: str) -> Forbidden | None:
    if ctx.role == "owner":
        return None
    if request.employee_id == ctx.employee_id:
        return Forbidden("Another manager or the owner decides your own leave", code="own_leave")
    if not permissions.has(session, ctx, key):
        return permissions.refuse(key)
    if not permissions.people(session, ctx, "leave", permissions.PERMISSIONS[key].action).covers(
            employee.id, request.branch_id):
        return Forbidden("This person is outside your data scope", code="branch_forbidden")
    if _only_owner_decides(session, employee):
        return Forbidden("The owner decides a manager's leave", code="leave_owner_decides")
    if key != "leave.cancel_approved" and policy(session, ctx.organization_id)["independent_approval"] \
            and ctx.user_id in (request.requested_by_user_id, request.edited_by_user_id):
        return Forbidden("Whoever entered or corrected this request does not decide it", code="leave_independent_approval")
    return None


def _decider(session: Session, ctx: TenantContext, request: LeaveRequest, employee: Employee, key: str) -> None:
    refused = _why_not_decide(session, ctx, request, employee, key)
    if refused is not None:
        raise refused


def policy(session: Session, organization_id: str) -> dict:
    row = session.get(LeavePolicy, organization_id)
    return {"independent_approval": bool(row and row.independent_approval)}


def set_policy(session: Session, ctx: TenantContext, *, independent_approval: bool) -> dict:
    permissions.require(session, ctx, "leave.configure")
    row = session.get(LeavePolicy, ctx.organization_id)
    if row is None:
        row = LeavePolicy(organization_id=ctx.organization_id)
        session.add(row)
    row.independent_approval, row.updated_by_user_id, row.updated_at = independent_approval, ctx.user_id, timeutil.now()
    session.commit()
    return policy(session, ctx.organization_id)


# --------------------------------------------------------------------------- history


def _event(session: Session, ctx: TenantContext, request: LeaveRequest, action: str, *, changes: dict | None = None,
           note: str | None = None) -> None:
    user = session.get(User, ctx.user_id) if ctx.user_id not in (None, "system") else None
    session.flush()
    seq = session.execute(select(func.max(LeaveEvent.seq)).where(LeaveEvent.request_id == request.id)).scalar() or 0
    session.add(LeaveEvent(request_id=request.id, seq=seq + 1, action=action, user_id=user.id if user else None,
                           actor_name=user.full_name if user else None, note=note,
                           changes_json=json.dumps(changes, ensure_ascii=False, default=str) if changes else None))


def _shown(key: str, value) -> str | None:
    if value is None:
        return "Cả ngày" if key == "day_part" else None
    if isinstance(value, date):
        return f"{value:%d/%m/%Y}"
    return {"leave_type": TYPE_LABELS, "day_part": PART_LABELS}.get(key, {}).get(value, f"{value:g}" if isinstance(value, float)
                                                                                else str(value))


def _describe(request: LeaveRequest) -> str:
    when = f"{request.start_day:%d/%m/%Y}" + (f" - {request.end_day:%d/%m/%Y}" if request.end_day != request.start_day else "")
    return f"{TYPE_LABELS[request.leave_type]}, {when}" + (f" ({PART_LABELS[request.day_part]})" if request.day_part else "") \
        + (f": {request.reason}" if request.reason else "")


def _tell_deciders(session: Session, ctx: TenantContext, request: LeaveRequest, employee: Employee) -> None:
    people = permissions.users_with(session, ctx.organization_id, "leave.approve", request.branch_id) - {employee.user_id}
    if _only_owner_decides(session, employee):
        people &= notifications.role_users(session, ctx.organization_id, ("owner",))
    notifications.send(session, ctx.organization_id, people, "approval", f"{employee.full_name} xin nghỉ phép",
                       _describe(request), link="leave", skip=ctx.user_id)


def _tell_employee(session: Session, ctx: TenantContext, request: LeaveRequest, employee: Employee, title: str) -> None:
    notifications.send(session, ctx.organization_id, {employee.user_id}, "approval", title,
                       _describe(request) + (f". {request.decision_note}" if request.decision_note else ""), link="leave",
                       skip=ctx.user_id)


# --------------------------------------------------------------------------- the rules of a request


def _annual_taken(session: Session, employee_id: str, year: int, *, exclude_id: str | None = None) -> tuple[float, float]:
    """(approved, pending) annual-leave days starting in this year."""
    rows = session.execute(
        select(LeaveRequest.id, LeaveRequest.status, LeaveRequest.days).where(
            LeaveRequest.employee_id == employee_id, LeaveRequest.leave_type == "annual",
            LeaveRequest.status.in_(OPEN),
            LeaveRequest.start_day >= date(year, 1, 1), LeaveRequest.start_day <= date(year, 12, 31))
    ).all()
    approved = sum(d for i, s, d in rows if s == "approved" and i != exclude_id)
    pending = sum(d for i, s, d in rows if s == "pending" and i != exclude_id)
    return _n(approved), _n(pending)


def balance(session: Session, employee: Employee, year: int) -> dict:
    approved, pending = _annual_taken(session, employee.id, year)
    total = allowance(employee, year)
    return {"allowance": total, "used": approved, "pending": pending, "remaining": total - approved - pending}


def _check_balance(session: Session, employee: Employee, request_start: date, days: float, exclude_id: str | None = None) -> None:
    year = request_start.year
    approved, pending = _annual_taken(session, employee.id, year, exclude_id=exclude_id)
    remaining = allowance(employee, year) - approved - pending
    if days > remaining:
        raise Conflict(
            "Not enough annual leave left; use unpaid leave for the rest",
            code="leave_balance_exceeded", details={"remaining": max(0, remaining), "year": year},
        )


def _check_months_open(session: Session, branch_id: str, start_day: date, end_day: date) -> None:
    """A month whose payroll is closed keeps its days off as they were counted."""
    closed = session.execute(select(PayrollPeriod.month).where(
        PayrollPeriod.branch_id == branch_id, PayrollPeriod.month >= f"{start_day:%Y-%m}",
        PayrollPeriod.month <= f"{end_day:%Y-%m}").order_by(PayrollPeriod.month).limit(1)).scalar()
    if closed:
        raise Conflict("Payroll for this month is closed", code="payroll_month_closed", details={"month": closed})


def _check_dates(session: Session, employee: Employee, branch: Branch, *, leave_type: str, start_day: date, end_day: date,
                 day_part: str | None, exclude_id: str | None = None) -> float:
    if leave_type not in LEAVE_TYPES:
        raise InvalidRequest(f"leave_type must be one of {LEAVE_TYPES}")
    if end_day < start_day:
        raise InvalidRequest("Leave must end on or after the day it starts", code="leave_dates")
    if day_part is not None and (day_part not in PART_LABELS or start_day != end_day):
        raise InvalidRequest("Half a day off is the morning or the afternoon of one day", code="leave_half_day")
    days = count_days(start_day, end_day, day_part)
    if days > MAX_DAYS:
        raise InvalidRequest(f"At most {MAX_DAYS} days per request", code="leave_too_long")
    today = timeutil.local_today(branch.timezone)
    if start_day < today - timedelta(days=MAX_DAYS_BACK) or start_day > today + timedelta(days=MAX_DAYS_AHEAD):
        raise InvalidRequest("Leave must start within a month back and a year ahead", code="leave_out_of_range")
    _check_months_open(session, branch.id, start_day, end_day)
    query = select(LeaveRequest.id).where(
        LeaveRequest.employee_id == employee.id, LeaveRequest.status.in_(OPEN),
        LeaveRequest.start_day <= end_day, LeaveRequest.end_day >= start_day)
    if day_part:  # the morning and the afternoon of a day may be two requests
        query = query.where(or_(LeaveRequest.day_part.is_(None), LeaveRequest.day_part == day_part))
    if exclude_id:
        query = query.where(LeaveRequest.id != exclude_id)
    if session.execute(query.limit(1)).first():
        raise Conflict("These days overlap another leave request", code="leave_overlap")
    if leave_type == "annual":
        _check_balance(session, employee, start_day, days, exclude_id)
    return days


# --------------------------------------------------------------------------- writing one


def create_request(
    session: Session, ctx: TenantContext, *, employee_id: str | None, leave_type: str, start_day: date,
    end_day: date, reason: str | None = None, day_part: str | None = None, draft: bool = False,
) -> LeaveRequest:
    """One's own request, or one entered for somebody else (kept with the name of who entered it)."""
    employee_id = employee_id or ctx.employee_id
    if employee_id is None:
        raise InvalidRequest("Your account is not linked to an employee record", code="no_employee_record")
    employee = _employee(session, ctx, employee_id)
    _check(session, ctx, employee, "leave.own_add", "leave.staff_add")
    if not employee.is_active:
        raise InvalidRequest("Employee is inactive", code="employee_inactive")
    branch = load_branch(session, ctx, employee.branch_id)
    days = _check_dates(session, employee, branch, leave_type=leave_type, start_day=start_day, end_day=end_day,
                        day_part=day_part)
    request = LeaveRequest(
        organization_id=ctx.organization_id, branch_id=employee.branch_id, employee_id=employee.id,
        leave_type=leave_type, start_day=start_day, end_day=end_day, days=days, day_part=day_part,
        reason=(reason or "").strip() or None, requested_by_user_id=ctx.user_id, status="draft" if draft else "pending",
    )
    session.add(request)
    _event(session, ctx, request, "created", note=_describe(request))
    if not draft:
        _tell_deciders(session, ctx, request, employee)
        if employee.id != ctx.employee_id:
            _tell_employee(session, ctx, request, employee, "Đơn nghỉ phép được lập cho bạn")
    session.commit()
    return request


def _merged(request: LeaveRequest, fields: dict) -> dict:
    """The request with the given fields changed; day_part and reason may be cleared, the others not."""
    return {k: fields[k] if k in fields and (fields[k] is not None or k in ("day_part", "reason")) else getattr(request, k)
            for k in ("leave_type", "start_day", "end_day", "day_part", "reason")}


def update_request(session: Session, ctx: TenantContext, request_id: str, **fields) -> LeaveRequest:
    """Correct a request not decided yet. What it was before stays in its history."""
    request, employee = _load(session, ctx, request_id)
    _check(session, ctx, employee, "leave.own_edit", "leave.staff_edit")
    if request.status not in EDITABLE:
        raise Conflict("A decided request is not edited: cancel or adjust it", code="leave_locked")
    values = _merged(request, fields)
    values["reason"] = (values["reason"] or "").strip() or None
    branch = load_branch(session, ctx, request.branch_id)
    _check_months_open(session, branch.id, request.start_day, request.end_day)
    values["days"] = _check_dates(session, employee, branch, **{k: v for k, v in values.items() if k != "reason"},
                                  exclude_id=request.id)
    changes = {k: [_shown(k, getattr(request, k)), _shown(k, v)] for k, v in values.items() if getattr(request, k) != v}
    if not changes:
        return request
    for key, value in values.items():
        setattr(request, key, value)
    request.edited_by_user_id, request.updated_at = ctx.user_id, timeutil.now()
    _event(session, ctx, request, "edited", changes=changes)
    if employee.id != ctx.employee_id:
        _tell_employee(session, ctx, request, employee, "Đơn nghỉ phép của bạn được sửa")
    session.commit()
    return request


def send(session: Session, ctx: TenantContext, request_id: str) -> LeaveRequest:
    """A draft, or a request sent back and corrected, goes to whoever decides."""
    request, employee = _load(session, ctx, request_id)
    _check(session, ctx, employee, "leave.own_send", "leave.staff_add")
    if request.status not in ("draft", "returned"):
        raise Conflict("This request was already sent", code="invalid_transition")
    branch = load_branch(session, ctx, request.branch_id)
    request.days = _check_dates(session, employee, branch, leave_type=request.leave_type, start_day=request.start_day,
                                end_day=request.end_day, day_part=request.day_part, exclude_id=request.id)
    request.status, request.updated_at = "pending", timeutil.now()
    request.decided_by_user_id = request.decided_at = request.decision_note = None
    _event(session, ctx, request, "sent")
    _tell_deciders(session, ctx, request, employee)
    session.commit()
    return request


# --------------------------------------------------------------------------- deciding


def _window(request: LeaveRequest, branch: Branch) -> tuple[datetime, datetime]:
    """The time taken off: whole days, or up to the afternoon shift, or from the end of the morning one."""
    from spa.services.workdays import HOURS  # noqa: PLC0415

    start, end = timeutil.range_bounds(request.start_day, request.end_day, branch.timezone)
    zone = timeutil.zone(branch.timezone)
    if request.day_part == "am":
        end = datetime.combine(request.start_day, HOURS["pm"][0], tzinfo=zone)
    elif request.day_part == "pm":
        start = datetime.combine(request.start_day, HOURS["am"][1], tzinfo=zone)
    return start, end


def approve(session: Session, ctx: TenantContext, request_id: str, *, note: str | None = None) -> dict:
    request, employee = _load(session, ctx, request_id)
    _decider(session, ctx, request, employee, "leave.approve")
    if request.status != "pending":
        raise Conflict("Only a pending request can be approved", code="invalid_transition")
    branch = load_branch(session, ctx, request.branch_id)
    _check_months_open(session, branch.id, request.start_day, request.end_day)
    start, end = _window(request, branch)
    now = timeutil.now()

    booked = [
        b for b in session.execute(
            select(Booking).where(booking_team.working([employee.id]), Booking.status.in_(ACTIVE_STATUSES),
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
    if request.day_part is None:  # someone may well have worked the other half of the day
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
                            Shift.start_at < end, Shift.end_at > start,
                            *(() if request.day_part else (Shift.start_at >= start,)))
    ).scalars().all()
    for shift in shifts:
        shift.status = "cancelled"
        shift.leave_request_id = request.id
    session.flush()
    for shift in shifts if request.day_part else ():  # the half they work
        left = (shift.start_at, start) if request.day_part == "pm" else (end, shift.end_at)
        if left[0] < left[1]:
            session.add(Shift(organization_id=shift.organization_id, branch_id=shift.branch_id, employee_id=employee.id,
                              start_at=left[0], end_at=left[1], note=f"Nửa ngày ({PART_LABELS[request.day_part]})",
                              leave_request_id=request.id))
    _decide(request, ctx, "approved", note)
    _event(session, ctx, request, "approved", note=request.decision_note)
    _tell_employee(session, ctx, request, employee, "Đơn nghỉ phép đã được duyệt")
    session.commit()
    return {"request": request, "cancelled_shifts": len(shifts)}


def _decide(request: LeaveRequest, ctx: TenantContext, status: str, note: str | None) -> None:
    request.status = status
    request.decided_by_user_id = ctx.user_id
    request.decided_at = timeutil.now()
    request.decision_note = (note or "").strip() or None


def reject(session: Session, ctx: TenantContext, request_id: str, *, note: str | None = None, back: bool = False) -> LeaveRequest:
    """Refuse it, or (``back``) return it to be corrected and sent again: then say what is wrong."""
    request, employee = _load(session, ctx, request_id)
    _decider(session, ctx, request, employee, "leave.reject")
    if request.status != "pending":
        raise Conflict("Only a pending request can be rejected", code="invalid_transition")
    if back and not (note or "").strip():
        raise InvalidRequest("Say what has to be corrected", code="decision_note_required")
    _decide(request, ctx, "returned" if back else "rejected", note)
    _event(session, ctx, request, request.status, note=request.decision_note)
    _tell_employee(session, ctx, request, employee,
                   "Đơn nghỉ phép được trả lại để sửa" if back else "Đơn nghỉ phép không được duyệt")
    session.commit()
    return request


def _restore_shifts(session: Session, request: LeaveRequest) -> int:
    """The shifts the approval cancelled go back, unless another shift took their place."""
    restored = 0
    rows = session.execute(select(Shift).where(Shift.leave_request_id == request.id)).scalars().all()
    for shift in rows:
        if shift.status == "planned":  # the half left to work
            shift.status, shift.leave_request_id = "cancelled", None
    session.flush()
    for shift in rows:
        if shift.leave_request_id is None:
            continue
        shift.leave_request_id = None
        clash = session.execute(
            select(Shift.id).where(Shift.employee_id == shift.employee_id, Shift.status == "planned",
                                   Shift.start_at < shift.end_at, Shift.end_at > shift.start_at).limit(1)
        ).first()
        if not clash:
            shift.status = "planned"
            restored += 1
    return restored


def _undo_approved(session: Session, ctx: TenantContext, request: LeaveRequest, employee: Employee) -> int:
    _decider(session, ctx, request, employee, "leave.cancel_approved")
    branch = load_branch(session, ctx, request.branch_id)
    _check_months_open(session, branch.id, request.start_day, request.end_day)
    if request.start_day <= timeutil.local_today(branch.timezone):
        raise Conflict("This leave has already started", code="leave_started")
    return _restore_shifts(session, request)


def cancel(session: Session, ctx: TenantContext, request_id: str, *, note: str | None = None) -> dict:
    """Withdraw a request. Not decided yet: the employee or a manager. Approved: a manager, before it starts;
    the shifts the approval cancelled go back on the schedule unless another shift took their place."""
    request, employee = _load(session, ctx, request_id)
    restored = 0
    if request.status in EDITABLE:
        _check(session, ctx, employee, "leave.own_withdraw", "leave.staff_edit", "leave.cancel_approved")
    elif request.status == "approved":
        _check(session, ctx, employee, "leave.own_view", "leave.cancel_approved")
        restored = _undo_approved(session, ctx, request, employee)
    else:
        raise Conflict("This request is already closed", code="invalid_transition")
    before = request.status
    request.status = "cancelled"
    if request.decided_at is None:
        request.decided_at = timeutil.now()
        request.decided_by_user_id = ctx.user_id
    _event(session, ctx, request, "cancelled", changes={"status": [STATUS_LABELS[before], STATUS_LABELS["cancelled"]]},
           note=(note or "").strip() or None)
    if employee.id != ctx.employee_id:
        _tell_employee(session, ctx, request, employee, "Đơn nghỉ phép của bạn đã bị hủy")
    session.commit()
    return {"request": request, "restored_shifts": restored}


def adjust(session: Session, ctx: TenantContext, request_id: str, *, note: str, **fields) -> LeaveRequest:
    """Change a leave already approved: it is cancelled and asked again with the new days, waiting for a decision;
    both stay in the history. In one go: when the new days are refused, the approved leave stands."""
    request, employee = _load(session, ctx, request_id)
    note = (note or "").strip()
    if not note:
        raise InvalidRequest("Say why the leave is adjusted", code="decision_note_required")
    if request.status != "approved":
        raise Conflict("Only an approved leave is adjusted", code="invalid_transition")
    _check(session, ctx, employee, "leave.own_view", "leave.cancel_approved")
    try:
        _undo_approved(session, ctx, request, employee)
        request.status = "cancelled"
        session.flush()
        values = _merged(request, fields)
        branch = load_branch(session, ctx, request.branch_id)
        days = _check_dates(session, employee, branch, **{k: v for k, v in values.items() if k != "reason"})
        new = LeaveRequest(organization_id=ctx.organization_id, branch_id=request.branch_id, employee_id=employee.id,
                           days=days, requested_by_user_id=ctx.user_id, status="pending", **values)
        session.add(new)
        _event(session, ctx, request, "adjusted", note=f"{note}. Thay bằng đơn mới: {_describe(new)}")
        _event(session, ctx, new, "created", note=f"Điều chỉnh đơn đã duyệt ({_describe(request)}). {note}")
        _tell_deciders(session, ctx, new, employee)
        _tell_employee(session, ctx, new, employee, "Đơn nghỉ phép đã duyệt được điều chỉnh, chờ duyệt lại")
        session.commit()
    except Exception:
        session.rollback()
        raise
    return new


# --------------------------------------------------------------------------- papers


def _files_dir() -> Path:
    return Path(settings.RECORD_FILES_DIR) / "leave"


def add_file(session: Session, ctx: TenantContext, request_id: str, *, filename: str, content_type: str, data: bytes) -> dict:
    """A hospital note, an invitation... also after approval (the note often comes later)."""
    request, employee = _load(session, ctx, request_id)
    _check(session, ctx, employee, "leave.own_edit" if permissions.has(session, ctx, "leave.own_edit") else "leave.own_add",
           "leave.staff_edit", "leave.staff_add")
    if request.status in ("cancelled", "rejected"):
        raise Conflict("This request is already closed", code="invalid_transition")
    content_type = (content_type or "").split(";")[0].strip().lower()
    if content_type not in FILE_TYPES or not data.startswith(FILE_TYPES[content_type]) or (
            content_type == "image/webp" and data[8:12] != b"WEBP"):
        raise InvalidRequest("Only JPEG, PNG, WebP or PDF files", code="invalid_file_type")
    if len(data) > settings.RECORD_FILE_MAX_BYTES:
        raise InvalidRequest("The file is too large", code="file_too_large",
                             details={"max_mb": settings.RECORD_FILE_MAX_BYTES // (1024 * 1024)})
    if session.execute(select(func.count()).select_from(LeaveFile).where(
            LeaveFile.request_id == request.id)).scalar_one() >= MAX_FILES:
        raise InvalidRequest(f"At most {MAX_FILES} files", code="too_many_files", details={"max": MAX_FILES})
    name = Path((filename or "tep").replace("\\", "/")).name.strip()[:200] or "tep"
    key = f"{ctx.organization_id}/{uuid.uuid4().hex}"
    path = _files_dir() / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    row = LeaveFile(request_id=request.id, filename=name, content_type=content_type, size_bytes=len(data), storage_key=key,
                    uploaded_by_user_id=ctx.user_id)
    session.add(row)
    _event(session, ctx, request, "file", note=f"Đính kèm {name}")
    session.commit()
    return _file_out(row)


def _file_out(row: LeaveFile) -> dict:
    return {"id": row.id, "filename": row.filename, "content_type": row.content_type, "size_bytes": row.size_bytes,
            "uploaded_at": row.uploaded_at}


def read_file(session: Session, ctx: TenantContext, file_id: str) -> tuple[LeaveFile, bytes]:
    row = session.get(LeaveFile, file_id)
    if row is None:
        raise NotFound("File not found", code="file_not_found")
    try:
        request, employee = _load(session, ctx, row.request_id)
        _check_view(session, ctx, request, employee)
    except (NotFound, Forbidden):
        raise NotFound("File not found", code="file_not_found") from None
    path = _files_dir() / row.storage_key
    if not path.is_file():
        raise NotFound("File not found", code="file_not_found")
    return row, path.read_bytes()


# --------------------------------------------------------------------------- days off, for schedules and payroll


def on_leave(session: Session, employee_id: str, day: date, start: datetime | None = None, end: datetime | None = None) -> bool:
    """Off that day; with ``start`` and ``end``, off during that time (half a day leaves the other half free)."""
    rows = session.execute(
        select(LeaveRequest).where(LeaveRequest.employee_id == employee_id, LeaveRequest.status == "approved",
                                   LeaveRequest.start_day <= day, LeaveRequest.end_day >= day)).scalars().all()
    if start is None or end is None:
        return bool(rows)
    windows = [_window(r, session.get(Branch, r.branch_id)) for r in rows]
    return any(a < end and b > start for a, b in windows)


def _approved(session: Session, branch_id: str, start_day: date, end_day: date) -> list[LeaveRequest]:
    return list(session.execute(
        select(LeaveRequest).where(LeaveRequest.branch_id == branch_id, LeaveRequest.status == "approved",
                                   LeaveRequest.start_day <= end_day, LeaveRequest.end_day >= start_day)).scalars())


def approved_days(session: Session, branch_id: str, start_day: date, end_day: date) -> dict[str, dict[date, str]]:
    """employee_id -> {day: leave_type} for approved leave in the period, whole days (two halves make one)."""
    out: dict[str, dict[date, str]] = defaultdict(dict)
    halves: dict[tuple[str, date], list[str]] = defaultdict(list)
    for r in _approved(session, branch_id, start_day, end_day):
        if r.day_part:
            halves[(r.employee_id, r.start_day)].append(r.leave_type)
            continue
        day = max(r.start_day, start_day)
        while day <= min(r.end_day, end_day):
            out[r.employee_id][day] = r.leave_type
            day += timedelta(days=1)
    for (employee_id, day), types in halves.items():
        if len(types) == 2 and types[0] == types[1]:
            out[employee_id][day] = types[0]
    return out


def approved_halves(session: Session, branch_id: str, start_day: date, end_day: date) -> dict[str, dict[date, list[tuple[str, str]]]]:
    """employee_id -> {day: [(am | pm, leave_type)]} for half days off that do not make a whole day of one kind."""
    out: dict[str, dict[date, list[tuple[str, str]]]] = defaultdict(lambda: defaultdict(list))
    for r in _approved(session, branch_id, start_day, end_day):
        if r.day_part:
            out[r.employee_id][r.start_day].append((r.day_part, r.leave_type))
    for days in out.values():
        for day in [d for d, parts in days.items() if len(parts) == 2 and parts[0][1] == parts[1][1]]:
            del days[day]
    return out


# --------------------------------------------------------------------------- reading


def _check_view(session: Session, ctx: TenantContext, request: LeaveRequest, employee: Employee) -> None:
    _check(session, ctx, employee, "leave.own_view", "leave.view")
    if request.status == "draft" and employee.id != ctx.employee_id and request.requested_by_user_id != ctx.user_id:
        raise NotFound("Leave request not found")  # somebody's draft is theirs until sent


def request_out(session: Session, request: LeaveRequest, ctx: TenantContext | None = None) -> dict:
    employee = session.get(Employee, request.employee_id)
    decider = session.get(User, request.decided_by_user_id) if request.decided_by_user_id else None
    requester = session.get(User, request.requested_by_user_id) if request.requested_by_user_id else None
    editor = session.get(User, request.edited_by_user_id) if request.edited_by_user_id else None
    out = {
        "id": request.id,
        "employee_id": request.employee_id,
        "employee_name": employee.full_name if employee else "?",
        "department": employee.department if employee else None,
        "leave_type": request.leave_type,
        "start_day": request.start_day,
        "end_day": request.end_day,
        "day_part": request.day_part,
        "days": _n(request.days),
        "reason": request.reason,
        "status": request.status,
        "status_label": STATUS_LABELS[request.status],
        "created_at": request.created_at,
        "updated_at": request.updated_at,
        "requested_by": requester.full_name if requester else None,
        "requested_by_self": bool(employee and requester and employee.user_id == requester.id),
        "edited_by": editor.full_name if editor else None,
        "decided_by": decider.full_name if decider else None,
        "decided_at": request.decided_at,
        "decision_note": request.decision_note,
        "files": [_file_out(f) for f in session.execute(select(LeaveFile).where(
            LeaveFile.request_id == request.id).order_by(LeaveFile.uploaded_at)).scalars()],
    }
    if ctx is not None:
        editable = request.status in EDITABLE

        def decides(key: str) -> bool:
            return _why_not_decide(session, ctx, request, employee, key) is None

        out["own"] = employee.id == ctx.employee_id
        out["owner_decides"] = _only_owner_decides(session, employee)
        out["can"] = {
            "edit": editable and _allowed(session, ctx, employee, "leave.own_edit", "leave.staff_edit"),
            "send": request.status in ("draft", "returned")
            and _allowed(session, ctx, employee, "leave.own_send", "leave.staff_add"),
            "withdraw": editable and _allowed(session, ctx, employee, "leave.own_withdraw", "leave.staff_edit",
                                              "leave.cancel_approved"),
            "approve": request.status == "pending" and decides("leave.approve"),
            "reject": request.status == "pending" and decides("leave.reject"),
            "cancel": request.status == "approved" and decides("leave.cancel_approved")
            and request.start_day > timeutil.local_today(session.get(Branch, request.branch_id).timezone),
            "attach": request.status not in ("cancelled", "rejected") and _allowed(
                session, ctx, employee, "leave.own_edit", "leave.staff_edit", "leave.staff_add"),
        }
    return out


def get_request(session: Session, ctx: TenantContext, request_id: str) -> dict:
    """One request with its whole history."""
    request, employee = _load(session, ctx, request_id)
    _check_view(session, ctx, request, employee)
    events = session.execute(select(LeaveEvent).where(LeaveEvent.request_id == request.id).order_by(LeaveEvent.seq)).scalars()
    return {**request_out(session, request, ctx), "events": [{
        "seq": e.seq, "action": e.action, "actor": e.actor_name, "at": e.created_at, "note": e.note,
        "changes": [{"label": FIELD_LABELS.get(k, "Trạng thái"), "before": b, "after": a}
                    for k, (b, a) in json.loads(e.changes_json).items()] if e.changes_json else []} for e in events]}


def _seen(session: Session, ctx: TenantContext, employee_column, branch_id: str):
    """SQL condition: one's own, and the staff in scope for whoever sees staff leave."""
    conditions = []
    if ctx.employee_id and permissions.has(session, ctx, "leave.own_view"):
        conditions.append(employee_column == ctx.employee_id)
    if permissions.has(session, ctx, "leave.view"):
        reach = permissions.people(session, ctx, "leave")
        if reach.branch_ids is None or branch_id in reach.branch_ids:
            conditions.append(reach.where(employee_column))
    return or_(*conditions) if conditions else None


def list_requests(session: Session, ctx: TenantContext, *, branch_id: str, year: int, status: str | None = None) -> list[dict]:
    """Requests touching this year, newest first. Staff see only their own."""
    load_branch(session, ctx, branch_id)
    seen = _seen(session, ctx, LeaveRequest.employee_id, branch_id)
    if seen is None:
        return []
    query = select(LeaveRequest).where(
        LeaveRequest.organization_id == ctx.organization_id, LeaveRequest.branch_id == branch_id,
        LeaveRequest.start_day <= date(year, 12, 31), LeaveRequest.end_day >= date(year, 1, 1), seen,
        or_(LeaveRequest.status != "draft", LeaveRequest.employee_id == (ctx.employee_id or "-"),
            LeaveRequest.requested_by_user_id == ctx.user_id))
    if status:
        query = query.where(LeaveRequest.status == status)
    rows = session.execute(query.order_by(LeaveRequest.start_day.desc(), LeaveRequest.created_at.desc())).scalars()
    return [request_out(session, r, ctx) for r in rows]


def balances(session: Session, ctx: TenantContext, *, branch_id: str, year: int) -> list[dict]:
    """Annual leave per employee for the year, plus other leave taken. Staff see only their own row."""
    load_branch(session, ctx, branch_id)
    seen = _seen(session, ctx, Employee.id, branch_id)
    if seen is None:
        return []
    query = select(Employee).where(Employee.organization_id == ctx.organization_id, Employee.branch_id == branch_id,
                                   Employee.is_active.is_(True), seen)
    other: dict[tuple[str, str], float] = defaultdict(int)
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
            "sick": _n(other[(employee.id, "sick")]),
            "personal": _n(other[(employee.id, "personal")]),
            "unpaid": _n(other[(employee.id, "unpaid")]),
        })
    return rows
