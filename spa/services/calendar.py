"""One call for the day calendar screen: who works, their shifts, and every booking with names."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.models import Booking, Customer, Employee, EmployeeSkill, Service, Shift
from spa.services import booking_team, customers as customer_records, permissions, workplaces
from spa.services.bookings import effective_status, own_bookings
from spa.tenancy import TenantContext, load_branch

CALENDAR_DEPARTMENTS = ("technician", "doctor")
HIDDEN_STATUSES = ("expired",)


def day_view(session: Session, ctx: TenantContext, *, branch_id: str, day: date) -> dict:
    """Columns are technicians/doctors of the branch plus anyone else with a booking that day.

    Technicians and doctors see only their own column and no customer phone numbers. Whoever only sees their own
    customers sees the others' visits as taken hours: without the phone, and without the name unless they receive them.
    """
    ctx = permissions.require(session, ctx, "bookings.view")
    branch = load_branch(session, ctx, branch_id)
    start, end = timeutil.day_bounds(day, branch.timezone)
    reach = permissions.people(session, ctx, "bookings")
    performer = not reach.everyone  # only their own column, or their team's
    now = timeutil.now()

    booking_query = select(Booking).where(
        Booking.organization_id == ctx.organization_id, Booking.branch_id == branch_id,
        Booking.start_at < end, Booking.block_end_at > start,
    )
    shift_query = select(Shift).where(
        Shift.organization_id == ctx.organization_id, Shift.branch_id == branch_id, Shift.status == "planned",
        Shift.start_at < end, Shift.end_at > start,
    )
    employee_query = select(Employee).where(
        Employee.organization_id == ctx.organization_id, workplaces.works_at(branch_id),
        Employee.is_active.is_(True),
    )
    if performer:
        booking_query = booking_query.where(own_bookings(session, ctx))
    bookings = [b for b in session.execute(booking_query.order_by(Booking.start_at)).scalars()
                if effective_status(b, now) not in HIDDEN_STATUSES]
    if performer:  # their own column (or their team's), and whoever does the visits they may see
        doing = reach.employee_ids | {b.employee_id for b in bookings if b.employee_id}
        shift_query = shift_query.where(Shift.employee_id.in_(doing))
        employee_query = employee_query.where(Employee.id.in_(doing))
    shifts = session.execute(shift_query.order_by(Shift.start_at)).scalars().all()
    here = {s.employee_id for s in shifts}  # who belongs to another branch shows on the days they work here
    teams = booking_team.of(session, bookings)
    booked_ids = {b.employee_id for b in bookings} | {e for people in teams.values() for e, _ in people}
    team_names = dict(session.execute(select(Employee.id, Employee.full_name).where(
        Employee.id.in_({e for people in teams.values() for e, _ in people}))).all())
    employees = [e for e in session.execute(employee_query.order_by(Employee.full_name)).scalars()
                 if e.id in booked_ids or e.department in CALENDAR_DEPARTMENTS and (
                     e.branch_id == branch_id or e.id in here)]
    shown = {e.id for e in employees}
    shifts = [s for s in shifts if s.employee_id in shown]

    customers = {c.id: c for c in session.execute(
        select(Customer).where(Customer.id.in_({b.customer_id for b in bookings}))).scalars()} if bookings else {}
    seen = customer_records.visible_ids(session, ctx, customers) if customers else set()
    names = customer_records.names(session, ctx, customers, at_the_desk=True)
    names |= {b.customer_id: customers[b.customer_id].full_name for b in bookings
              if b.created_by_user_id and b.created_by_user_id == ctx.user_id}
    qualified: dict[str, list[str]] = {}
    if bookings and not performer:
        for skill in session.execute(select(EmployeeSkill).where(
                EmployeeSkill.service_id.in_({b.service_id for b in bookings}),
                EmployeeSkill.employee_id.in_(shown))).scalars():
            qualified.setdefault(skill.service_id, []).append(skill.employee_id)
    services = {s.id: s for s in session.execute(
        select(Service).where(Service.organization_id == ctx.organization_id)).scalars()}

    return {
        "branch": {"id": branch.id, "name": branch.name, "timezone": branch.timezone},
        "day": day,
        "employees": [{"id": e.id, "full_name": e.full_name, "department": e.department} for e in employees],
        # Who may do each booked service, among the shown columns (to check a drag-and-drop move).
        "qualified": qualified,
        "shifts": [{"id": s.id, "employee_id": s.employee_id, "start_at": s.start_at, "end_at": s.end_at}
                   for s in shifts],
        "bookings": [
            {
                "id": b.id,
                "employee_id": b.employee_id,
                "customer_id": b.customer_id,
                "customer_name": names[b.customer_id],
                "customer_timezone": customers[b.customer_id].timezone,
                "customer_phone": None if performer or b.customer_id not in seen else customers[b.customer_id].phone,
                "customer_open": b.customer_id in seen,
                "service_id": b.service_id,
                "service_name": services[b.service_id].name,
                "start_at": b.start_at,
                "end_at": b.end_at,
                "block_end_at": b.block_end_at,
                "status": effective_status(b, now),
                "hold_expires_at": b.hold_expires_at,
                "channel": b.channel,
                "price_vnd": b.price_vnd,
                "price_varies": services[b.service_id].price_varies,
                "price_note": services[b.service_id].price_note,
                "charged_vnd": b.charged_vnd,
                "assistant_employee_id": b.assistant_employee_id,
                "sales_employee_id": b.sales_employee_id,
                "team": [{"id": e, "full_name": team_names.get(e, "?"), "role": role} for e, role in teams[b.id]],
                "version": b.version,
                "note": None if names[b.customer_id] == customer_records.HIDDEN_NAME else b.note,
                "conversation_id": b.conversation_id,
                "needs_assignment": b.needs_assignment,
                "accepted_at": b.accepted_at,
            }
            for b in bookings
        ],
    }
