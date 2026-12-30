"""The staff app: own attendance, the office network, weekly schedule requests and the profile photo."""

from __future__ import annotations

import base64
import binascii
import ipaddress
import re
from datetime import date, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import Attendance, AttendanceNetwork, Booking, Employee, EmployeePhoto, Shift, WeekRequest
from spa.models.booking import ACTIVE_STATUSES
from spa.services import booking_team, commissions, leave, notifications, permissions, timesheet, workdays, workplaces
from spa.services.workdays import HOURS, WEEK_OFF_DAYS
from spa.tenancy import MANAGERS, TenantContext, load_branch

WEEKS_AHEAD = 4
MAX_PHOTO = 150_000


def _me(session: Session, ctx: TenantContext) -> Employee:
    employee = session.get(Employee, ctx.employee_id) if ctx.employee_id else None
    if employee is None or not employee.is_active:
        raise NotFound("Your account is not linked to an employee", code="no_employee")
    return employee


# --------------------------------------------------------------------------- attendance


def my_attendance(session: Session, ctx: TenantContext, *, start_day: date, end_day: date) -> list[dict]:
    employee = _me(session, ctx)
    if end_day < start_day or (end_day - start_day).days > 366:
        raise InvalidRequest("Pick at most one year, start before end", code="invalid_period")
    start, end = timeutil.range_bounds(start_day, end_day, load_branch(session, ctx, employee.branch_id).timezone)
    rows = session.execute(select(Attendance, Shift).outerjoin(Shift, Shift.id == Attendance.shift_id).where(
        Attendance.employee_id == employee.id, Attendance.check_in_at >= start, Attendance.check_in_at < end,
    ).order_by(Attendance.check_in_at)).all()
    return [{**{c.key: getattr(a, c.key) for c in Attendance.__table__.columns},
             "shift_start_at": s.start_at if s else None, "shift_end_at": s.end_at if s else None} for a, s in rows]


def my_month(session: Session, ctx: TenantContext, month: str) -> dict:
    """The employee's own công in a month against the standard of their branch, as payroll counts it."""
    employee = _me(session, ctx)
    first, last = commissions.parse_month(month)
    branch = load_branch(session, ctx, employee.branch_id)
    own = timesheet.days(session, ctx.organization_id, branch, first, last, [employee]).get(employee.id, {})
    today = timeutil.local_today(branch.timezone)
    done = timesheet.totals({d: e for d, e in own.items() if d <= today})
    return {"month": month, "workdays": workdays.standard(session, ctx.organization_id, branch.id, month),
            "worked_units": done["worked_units"], "paid_units": done["paid_units"]}


def _parse(value: str) -> list[str]:
    parts = [p for p in re.split(r"[,;\s]+", value) if p]
    for part in parts:
        try:
            network = ipaddress.ip_network(part, strict=False)
        except ValueError as exc:
            raise InvalidRequest(f"Not an IP address or range: {part}", code="invalid_ip") from exc
        if network.prefixlen < (16 if network.version == 4 else 32):
            raise InvalidRequest(f"This range is too wide: {part}", code="invalid_ip")
    return parts


def network_state(session: Session, branch_id: str, ip: str | None) -> dict:
    """Whether this address belongs to the branch. ``configured`` is False until the owner enters its addresses."""
    row = session.get(AttendanceNetwork, branch_id)
    if row is None:
        return {"configured": False, "allowed": False}
    try:
        address = ipaddress.ip_address(ip or "")
    except ValueError:
        return {"configured": True, "allowed": False}
    if getattr(address, "ipv4_mapped", None):
        address = address.ipv4_mapped
    return {"configured": True, "allowed": any(address in ipaddress.ip_network(n, strict=False)
                                               for n in row.addresses.split(", "))}


def _state_of(session: Session, employee: Employee, ip: str | None) -> dict:
    """On the network of any branch they work at; a shift about now at a branch without one asks for none."""
    home = network_state(session, employee.branch_id, ip)
    others = workplaces.all_of(session, employee)[1:]
    if not others or home["allowed"]:
        return home
    states = {b: network_state(session, b, ip) for b in others}
    now, near = timeutil.now(), timedelta(hours=2)
    there = session.execute(select(Shift.branch_id).where(
        Shift.employee_id == employee.id, Shift.branch_id.in_(others), Shift.status == "planned",
        Shift.start_at < now + near, Shift.end_at > now - near)).scalars().all()
    return next((s for b, s in states.items() if s["allowed"] or b in there and not s["configured"]), home)


def my_network(session: Session, ctx: TenantContext, ip: str | None) -> dict:
    return _state_of(session, _me(session, ctx), ip)


def require_network(session: Session, ctx: TenantContext, employee_id: str | None, method: str, ip: str | None) -> None:
    """Staff recording themselves must be on the branch's network, once it has one. Managers may still record by hand."""
    if method != "app" or (employee_id and employee_id != ctx.employee_id) or not ctx.employee_id:
        return
    employee = session.get(Employee, ctx.employee_id)
    if employee is None:
        return
    state = _state_of(session, employee, ip)
    if state["configured"] and not state["allowed"]:
        raise Forbidden("Connect to the company Wi-Fi to check in or out", code="network_not_allowed")


def get_networks(session: Session, ctx: TenantContext, *, branch_id: str, ip: str | None) -> dict:
    ctx = permissions.require(session, ctx, "attendance.view")
    load_branch(session, ctx, branch_id)
    row = session.get(AttendanceNetwork, branch_id)
    return {"addresses": row.addresses if row else "", "your_ip": ip, "updated_at": row.updated_at if row else None}


def set_networks(session: Session, ctx: TenantContext, *, branch_id: str, addresses: str, ip: str | None) -> dict:
    ctx = permissions.require(session, ctx, "attendance.configure")
    load_branch(session, ctx, branch_id)
    value = ", ".join(_parse(addresses))
    if len(value) > 1000:
        raise InvalidRequest("Too many addresses", code="invalid_ip")
    row = session.get(AttendanceNetwork, branch_id)
    if not value:
        if row is not None:
            session.delete(row)
    elif row is None:
        session.add(AttendanceNetwork(branch_id=branch_id, organization_id=ctx.organization_id, addresses=value,
                                      updated_by_user_id=ctx.user_id))
    else:
        row.addresses, row.updated_by_user_id, row.updated_at = value, ctx.user_id, timeutil.now()
    session.commit()
    return get_networks(session, ctx, branch_id=branch_id, ip=ip)


# --------------------------------------------------------------------------- weekly schedule


def _off(request: WeekRequest) -> list[date]:
    return [date.fromisoformat(d) for d in request.off_days.split(",") if d]


def _half(request: WeekRequest) -> dict[date, str]:
    return {date.fromisoformat(d[:10]): d[11:] for d in request.half_days.split(",") if d}


def _plan(request: WeekRequest | None) -> dict[date, str]:
    return {**dict.fromkeys(_off(request), "off"), **_half(request)} if request else {}


def _off_units(request: WeekRequest) -> float:
    """Days off asked for; two half days make one."""
    return len(_off(request)) + len(_half(request)) / 2


def request_out(request: WeekRequest, employee: Employee | None = None) -> dict:
    return {"id": request.id, "week": request.week, "off": _off(request), "half": _half(request), "note": request.note or "",
            "off_units": _off_units(request), "over": max(0, _off_units(request) - WEEK_OFF_DAYS),
            "status": request.status, "decision_note": request.decision_note, "updated_at": request.updated_at,
            "employee_id": request.employee_id, "employee_name": employee.full_name if employee else None,
            "department": employee.department if employee else None}


def _find(session: Session, employee_id: str, week: date) -> WeekRequest | None:
    return session.execute(select(WeekRequest).where(
        WeekRequest.employee_id == employee_id, WeekRequest.week == week)).scalar_one_or_none()


def _week(week: date) -> date:
    if week.weekday() != 0:
        raise InvalidRequest("A week starts on Monday", code="invalid_week")
    return week


def my_week_request(session: Session, ctx: TenantContext, week: date) -> dict | None:
    request = _find(session, _me(session, ctx).id, _week(week))
    return request_out(request) if request else None


def save_week_request(session: Session, ctx: TenantContext, *, week: date, off: list[date], note: str | None,
                      half: dict[date, str] | None = None) -> dict:
    employee = _me(session, ctx)
    _week(week)
    branch = load_branch(session, ctx, employee.branch_id)
    today = timeutil.local_today(branch.timezone)
    if week + timedelta(days=6) <= today or week > today + timedelta(weeks=WEEKS_AHEAD):
        raise InvalidRequest(f"Register this week or up to {WEEKS_AHEAD} weeks ahead", code="week_out_of_range")
    days, half = sorted(set(off)), dict(sorted((half or {}).items()))
    if any(not week <= d <= week + timedelta(days=6) for d in [*days, *half]):
        raise InvalidRequest("A day is outside this week", code="invalid_week")
    if set(days) & set(half) or set(half.values()) - {"am", "pm"}:
        raise InvalidRequest("A day is off, a morning or an afternoon", code="invalid_week")
    request = _find(session, employee.id, week)
    before, after = _plan(request), {**dict.fromkeys(days, "off"), **half}
    if any(d <= today and before.get(d) != after.get(d) for d in {*before, *after}):
        raise InvalidRequest("Today and past days cannot be changed", code="day_passed")
    if request is None:
        request = WeekRequest(organization_id=ctx.organization_id, branch_id=employee.branch_id,
                              employee_id=employee.id, week=week)
        session.add(request)
    request.branch_id = employee.branch_id
    request.off_days = ",".join(d.isoformat() for d in days)
    request.half_days = ",".join(f"{d.isoformat()}:{part}" for d, part in half.items())
    request.note = (note or "").strip() or None
    request.status, request.decided_by_user_id, request.decided_at, request.decision_note = "pending", None, None, None
    request.updated_at = timeutil.now()
    managers = notifications.role_users(session, ctx.organization_id, MANAGERS, employee.branch_id)
    notifications.send(session, ctx.organization_id, managers, "approval", f"{employee.full_name} đăng ký lịch tuần",
                       _describe(request), link="leave", skip=ctx.user_id)
    session.commit()
    return request_out(request)


NAMES = ("thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật")


def _describe(request: WeekRequest) -> str:
    plan, week = _plan(request), request.week
    parts = [label + ", ".join(NAMES[d.weekday()] for d in sorted(plan) if plan[d] == kind) for kind, label in
             (("off", "nghỉ "), ("am", "chỉ làm sáng "), ("pm", "chỉ làm chiều ")) if kind in plan.values()]
    return f"Tuần {week:%d/%m} - {week + timedelta(days=6):%d/%m/%Y}: " + ("; ".join(parts) or "làm cả tuần") \
        + (f" (nghỉ {_off_units(request):g} ngày, quá {WEEK_OFF_DAYS} ngày mỗi tuần)".replace(".", ",")
           if _off_units(request) > WEEK_OFF_DAYS else "")


def list_week_requests(session: Session, ctx: TenantContext, *, branch_id: str, status: str = "pending") -> list[dict]:
    ctx = permissions.require(session, ctx, "shifts.week_approve")
    reach = permissions.people(session, ctx, "staff", "approve")
    branch = load_branch(session, ctx, branch_id)
    today = timeutil.local_today(branch.timezone)
    rows = session.execute(select(WeekRequest, Employee).join(Employee, Employee.id == WeekRequest.employee_id).where(
        WeekRequest.branch_id == branch_id, WeekRequest.status == status, reach.where(WeekRequest.employee_id), WeekRequest.week > today - timedelta(days=7),
    ).order_by(WeekRequest.week, Employee.full_name)).all()
    return [request_out(r, e) for r, e in rows]


def _to_decide(session: Session, ctx: TenantContext, request_id: str,
               key: str = "shifts.week_approve") -> tuple[WeekRequest, Employee]:
    ctx = permissions.require(session, ctx, key)
    request = session.get(WeekRequest, request_id)
    if request is None or request.organization_id != ctx.organization_id:
        raise NotFound("Schedule request not found")
    ctx.check_branch(request.branch_id)
    if not permissions.people(session, ctx, "staff", "approve").covers(request.employee_id, request.branch_id):
        raise NotFound("Schedule request not found")
    if request.employee_id == ctx.employee_id and ctx.role != "owner":
        raise Forbidden("Another manager or the owner decides your own schedule", code="own_leave")
    if request.status != "pending":
        raise Conflict("This request was already decided", code="invalid_transition")
    return request, session.get(Employee, request.employee_id)


def _decide(session: Session, ctx: TenantContext, request: WeekRequest, employee: Employee, status: str,
            note: str | None) -> dict:
    request.status, request.decided_by_user_id, request.decided_at = status, ctx.user_id, timeutil.now()
    request.decision_note = (note or "").strip()[:500] or None
    title = "Lịch làm việc đã được duyệt" if status == "approved" else "Lịch làm việc chưa được duyệt"
    body = _describe(request) + (f". {request.decision_note}" if request.decision_note else "")
    notifications.send(session, ctx.organization_id, {employee.user_id}, "approval", title, body, link="schedule",
                       skip=ctx.user_id)
    session.commit()
    return request_out(request, employee)


def approve_week(session: Session, ctx: TenantContext, request_id: str, *, note: str | None = None) -> dict:
    """Days off lose their shifts, half days get the shift of that half, full days without a shift get the whole
    day. Refused as a whole while a customer is booked outside the new hours. Today and earlier stay as they are."""
    request, employee = _to_decide(session, ctx, request_id)
    branch = load_branch(session, ctx, request.branch_id)
    tz, today, wanted = timeutil.zone(branch.timezone), timeutil.local_today(branch.timezone), _plan(request)
    added = cancelled = 0
    for day in (d for d in (request.week + timedelta(days=n) for n in range(7)) if d > today):
        kind = wanted.get(day, "full")
        start, end = timeutil.day_bounds(day, branch.timezone)
        hours = {k: tuple(datetime.combine(day, t, tzinfo=tz) for t in v) for k, v in HOURS.items()}
        found = session.execute(select(Shift).where(
            Shift.employee_id == employee.id, Shift.status == "planned", Shift.start_at >= start, Shift.start_at < end,
        )).scalars().all()
        if kind != "off":
            # A full day keeps the shifts already planned, unless one is the half day of an earlier request.
            halves = (hours["am"], hours["pm"])
            keep = [s for s in found if (s.start_at, s.end_at) == hours[kind]
                    or kind == "full" and (len(found) > 1 or (s.start_at, s.end_at) not in halves
                                           or leave.on_leave(session, employee.id, day))]
        else:
            keep = []
        drop = [s for s in found if s not in keep]
        if kind != "full":
            outside = [booking_team.working([employee.id]), Booking.status.in_(ACTIVE_STATUSES), Booking.start_at < end,
                       Booking.end_at > start]
            if kind != "off":
                outside.append(or_(Booking.start_at < hours[kind][0], Booking.end_at > hours[kind][1]))
            if session.execute(select(Booking.id).where(*outside).limit(1)).first():
                session.rollback()
                raise Conflict("A customer is booked with this employee outside the new hours; move the booking first",
                               code="week_has_bookings", details={"day": day.isoformat()})
        for shift in drop:
            shift.status = "cancelled"
            cancelled += 1
        session.flush()
        if kind == "off" or keep or leave.on_leave(session, employee.id, day):
            continue
        start_at, end_at = hours[kind]
        overlap = session.execute(select(Shift.id).where(
            Shift.employee_id == employee.id, Shift.status == "planned", Shift.start_at < end_at,
            Shift.end_at > start_at).limit(1)).first()
        if not overlap:
            session.add(Shift(organization_id=ctx.organization_id, branch_id=drop[0].branch_id if drop else employee.branch_id,
                              employee_id=employee.id, start_at=start_at, end_at=end_at, note="Lịch tuần đã duyệt"))
            added += 1
    return {**_decide(session, ctx, request, employee, "approved", note), "added": added, "cancelled": cancelled}


def reject_week(session: Session, ctx: TenantContext, request_id: str, *, note: str | None = None) -> dict:
    request, employee = _to_decide(session, ctx, request_id, "shifts.week_reject")
    return _decide(session, ctx, request, employee, "rejected", note)


# --------------------------------------------------------------------------- photo


def my_photo(session: Session, ctx: TenantContext) -> dict:
    row = session.get(EmployeePhoto, _me(session, ctx).id)
    return {"photo": row.data_url if row else None}


def set_photo(session: Session, ctx: TenantContext, photo: str | None) -> dict:
    employee = _me(session, ctx)
    row = session.get(EmployeePhoto, employee.id)
    if not photo:
        if row is not None:
            session.delete(row)
    else:
        head, _, data = photo.partition(",")
        try:
            raw = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            raw = b""
        if head != "data:image/jpeg;base64" or not raw.startswith(b"\xff\xd8\xff") or len(photo) > MAX_PHOTO:
            raise InvalidRequest("Send a small JPEG photo", code="invalid_photo")
        if row is None:
            session.add(EmployeePhoto(employee_id=employee.id, organization_id=ctx.organization_id, data_url=photo))
        else:
            row.data_url, row.updated_at = photo, timeutil.now()
    session.commit()
    return my_photo(session, ctx)
