"""Work shifts. A shift is what makes an employee bookable."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import Attendance, Booking, Branch, Customer, Employee, Service, Shift
from spa.models.booking import ACTIVE_STATUSES
from spa.services import booking_team, leave, permissions, workplaces
from spa.tenancy import TenantContext, load_branch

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
    """Create several shifts atomically: all are saved or none are.

    The owner and managers arrange shifts (a manager limited to a branch: only that branch's staff);
    the rest of the settings stay the owner's. ``branch_id``: where the shift is, for staff who work at several."""
    ctx = permissions.require(session, ctx, "shifts.add")
    created: list[Shift] = []
    for index, item in enumerate(items):
        employee = session.get(Employee, item["employee_id"])
        if employee is None or employee.organization_id != ctx.organization_id or not employee.is_active:
            session.rollback()
            raise NotFound("Employee not found", details={"index": index})
        branch = load_branch(session, ctx, item.get("branch_id") or employee.branch_id)
        if branch.id not in workplaces.all_of(session, employee):
            session.rollback()
            raise InvalidRequest("This person does not work at that branch", code="employee_other_branch",
                                 details={"index": index})
        start = timeutil.require_aware(item["start_at"], "start_at")
        end = timeutil.require_aware(item["end_at"], "end_at")
        if end <= start or (end - start).total_seconds() > MAX_SHIFT_HOURS * 3600:
            session.rollback()
            raise InvalidRequest(f"Shift must end after it starts and last at most {MAX_SHIFT_HOURS} hours", details={"index": index})
        if _overlapping_shift(session, employee.id, start, end) is not None:
            session.rollback()
            raise Conflict("Shift overlaps another shift of this employee", code="shift_overlap", details={"index": index})
        local_day = start.astimezone(timeutil.zone(branch.timezone)).date()
        if leave.on_leave(session, employee.id, local_day, start, end):
            session.rollback()
            raise Conflict("Employee is on approved leave that day", code="employee_on_leave",
                           details={"index": index, "day": local_day.isoformat()})
        shift = Shift(
            organization_id=ctx.organization_id,
            branch_id=branch.id,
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
    ctx = permissions.require(session, ctx, "shifts.cancel")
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
            booking_team.working([shift.employee_id]),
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


def _my_reach(session: Session, ctx: TenantContext):
    """Everyone's shifts for whoever sees the team's schedule or books visits; a performer's own."""
    if permissions.has_any(session, ctx, "schedule.team_view", "bookings.add", "attendance.view"):
        return permissions.people(session, ctx, "staff").where(Shift.employee_id)
    return Shift.employee_id == (ctx.employee_id or "-")


def list_shifts(
    session: Session,
    ctx: TenantContext,
    *,
    branch_id: str,
    start_day: date,
    end_day: date,
    employee_id: str | None = None,
    elsewhere: bool = False,
) -> list[Shift]:
    """``elsewhere``: also the shifts at other branches of whoever works at this one, so nobody is planned twice."""
    ctx = permissions.require(session, ctx, "shifts.view")
    branch = load_branch(session, ctx, branch_id)
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
    query = select(Shift).where(
        Shift.organization_id == ctx.organization_id,
        or_(Shift.branch_id == branch_id, Shift.employee_id.in_(select(Employee.id).where(
            Employee.organization_id == ctx.organization_id, workplaces.works_at(branch_id))))
        if elsewhere else Shift.branch_id == branch_id,
        _my_reach(session, ctx),
        Shift.status == "planned",
        Shift.start_at < end,
        Shift.end_at > start,
    )
    if employee_id:
        query = query.where(Shift.employee_id == employee_id)
    return list(session.execute(query.order_by(Shift.start_at)).scalars())


def _covers(session: Session, ctx: TenantContext, employee_id: str) -> bool:
    employee = session.get(Employee, employee_id)
    return employee is not None and permissions.people(session, ctx, "staff").covers(employee.id, employee.branch_id)


def week_of(session: Session, ctx: TenantContext, *, start_day: date, days: int = 7,
            employee_id: str | None = None) -> dict:
    """One employee's working week: shifts, bookings and approved leave per day, with the hours.

    Staff see their own; the owner and managers may pass ``employee_id`` to see anyone's in their branches.
    """
    if employee_id is None or employee_id == ctx.employee_id:
        if ctx.employee_id is None:
            raise NotFound("Your account is not linked to an employee", code="no_employee")
        employee_id = ctx.employee_id
    elif not permissions.has(session, ctx, "schedule.team_view") or not _covers(session, ctx, employee_id):
        raise Forbidden("You can only see your own schedule", code="not_your_schedule")
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id:
        raise NotFound("Employee not found")
    branch = load_branch(session, ctx, employee.branch_id)
    end_day = start_day + timedelta(days=days - 1)
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
    tz = timeutil.zone(branch.timezone)
    shift_rows = session.execute(select(Shift).where(
        Shift.employee_id == employee.id, Shift.status == "planned", Shift.start_at < end, Shift.end_at > start,
    ).order_by(Shift.start_at)).scalars().all()
    booking_rows = session.execute(select(Booking).where(
        booking_team.working([employee.id]), Booking.start_at >= start, Booking.start_at < end,
        Booking.status.in_((*ACTIVE_STATUSES, "completed", "no_show")),
    ).order_by(Booking.start_at)).scalars().all()
    services = dict(session.execute(select(Service.id, Service.name).where(
        Service.id.in_({b.service_id for b in booking_rows}))).all()) if booking_rows else {}
    customers = dict(session.execute(select(Customer.id, Customer.full_name).where(
        Customer.id.in_({b.customer_id for b in booking_rows}))).all()) if booking_rows else {}
    names = _other_branches(session, ctx, branch.id)
    off = leave.approved_days(session, branch.id, start_day, end_day).get(employee.id, {})
    halves = leave.approved_halves(session, branch.id, start_day, end_day).get(employee.id, {})
    out_days = []
    for n in range(days):
        day = start_day + timedelta(days=n)
        day_shifts = [s for s in shift_rows if s.start_at.astimezone(tz).date() == day]
        day_bookings = [b for b in booking_rows if b.start_at.astimezone(tz).date() == day]
        out_days.append({
            "day": day,
            "leave": off.get(day),
            "half_leave": [{"part": p, "leave_type": t} for p, t in halves.get(day, [])],
            "shifts": [{"id": s.id, "start_at": s.start_at, "end_at": s.end_at, "note": s.note,
                        "branch_name": names.get(s.branch_id)} for s in day_shifts],
            "bookings": [{"id": b.id, "start_at": b.start_at, "end_at": b.end_at, "status": b.status,
                          "service_name": services.get(b.service_id), "customer_name": customers.get(b.customer_id),
                          "note": b.note, "channel": b.channel, "accepted_at": b.accepted_at,
                          "branch_name": names.get(b.branch_id), "helping": b.employee_id != employee.id}
                         for b in day_bookings],
            "shift_minutes": sum(int((s.end_at - s.start_at).total_seconds() // 60) for s in day_shifts),
            "booked_minutes": sum(int((b.end_at - b.start_at).total_seconds() // 60) for b in day_bookings
                                  if b.status != "no_show"),
        })
    return {
        "employee": {"id": employee.id, "full_name": employee.full_name, "department": employee.department},
        "branch_id": branch.id, "start_day": start_day, "end_day": end_day, "days": out_days,
        "shift_minutes": sum(d["shift_minutes"] for d in out_days),
        "booked_minutes": sum(d["booked_minutes"] for d in out_days),
    }


def _other_branches(session: Session, ctx: TenantContext, branch_id: str) -> dict[str, str]:
    return dict(session.execute(select(Branch.id, Branch.name).where(
        Branch.organization_id == ctx.organization_id, Branch.id != branch_id)).all())


def team_schedule(session: Session, ctx: TenantContext, *, branch_id: str, start_day: date, days: int = 7) -> dict:
    """Everyone's shifts, leave and number of bookings per day, past or to come (owner and managers)."""
    ctx = permissions.require(session, ctx, "schedule.team_view")
    branch = load_branch(session, ctx, branch_id)
    end_day = start_day + timedelta(days=days - 1)
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
    tz = timeutil.zone(branch.timezone)
    reach = permissions.people(session, ctx, "staff")
    people = session.execute(select(Employee).where(
        Employee.organization_id == ctx.organization_id, workplaces.works_at(branch.id), reach.where(Employee.id),
        Employee.department != "collaborator").order_by(Employee.full_name)).scalars().all()
    planned: dict[tuple[str, date], list[Shift]] = {}
    names = _other_branches(session, ctx, branch.id)
    for s in session.execute(select(Shift).where(Shift.employee_id.in_([e.id for e in people]), Shift.status == "planned",
                                                 Shift.start_at < end, Shift.end_at > start).order_by(Shift.start_at)).scalars():
        planned.setdefault((s.employee_id, s.start_at.astimezone(tz).date()), []).append(s)
    booked: dict[tuple[str, date], int] = {}
    for employee_id, at in session.execute(select(Booking.employee_id, Booking.start_at).where(
            Booking.branch_id == branch.id, Booking.start_at >= start, Booking.start_at < end,
            Booking.status.in_((*ACTIVE_STATUSES, "completed")))):
        key = (employee_id, at.astimezone(tz).date())
        booked[key] = booked.get(key, 0) + 1
    off, halves = {}, {}
    for home in sorted({branch.id, *(e.branch_id for e in people)}):
        off |= leave.approved_days(session, home, start_day, end_day)
        halves |= leave.approved_halves(session, home, start_day, end_day)
    dates = [start_day + timedelta(days=n) for n in range(days)]
    rows = []
    for e in people:
        cells = [{"day": d, "leave": off.get(e.id, {}).get(d),
                  "half_leave": [{"part": p, "leave_type": t} for p, t in halves.get(e.id, {}).get(d, [])], "bookings": booked.get((e.id, d), 0),
                  "shifts": [{"start_at": s.start_at, "end_at": s.end_at, "branch_name": names.get(s.branch_id)} for s in planned.get((e.id, d), [])]} for d in dates]
        # Someone who left still shows in the weeks they worked.
        if e.is_active or any(c["shifts"] or c["bookings"] for c in cells):
            rows.append({"id": e.id, "full_name": e.full_name, "department": e.department, "days": cells})
    return {"start_day": start_day, "end_day": end_day, "days": dates, "employees": rows}
