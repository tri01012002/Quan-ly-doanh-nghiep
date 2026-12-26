"""Work by category (phân việc theo hạng mục): category leads, the assignment queue and "Đã nhận việc".

* The owner names leads per service category (Cấu hình → Phân việc theo hạng mục).
* A lead sees the queue of their categories: bookings customers made themselves with "anyone",
  where the system picked the person (keep it or give it to someone else free at that time), and
  bookings starting soon that the performer has not accepted yet. Owner, managers and the front desk
  see every category.
* The performer taps "Đã nhận việc" on their booking; moving the booking clears it.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import Booking, Branch, CategoryLead, Employee, Membership, Service, User
from spa.models.booking import ACTIVE_STATUSES
from spa.models.catalog import SERVICE_CATEGORIES
from spa.services import bookings, notifications, permissions
from spa.services import customers as customer_records
from spa.tenancy import TenantContext, load_branch

# "Not accepted yet" lists bookings starting within this many hours.
UNACCEPTED_WINDOW_HOURS = 24


# --------------------------------------------------------------------------- leads (settings)


def list_leads(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "category_leads.view")
    rows = session.execute(
        select(CategoryLead, User.full_name).join(User, User.id == CategoryLead.user_id)
        .where(CategoryLead.organization_id == ctx.organization_id).order_by(User.full_name)
    ).all()
    out = {c: [] for c in SERVICE_CATEGORIES}
    for lead, name in rows:
        out[lead.category].append({"user_id": lead.user_id, "full_name": name, "branch_id": lead.branch_id})
    return {"categories": out}


def set_leads(session: Session, ctx: TenantContext, category: str, user_ids: list[str]) -> dict:
    """Replace the leads of one category (every branch)."""
    ctx = permissions.require(session, ctx, "category_leads.assign")
    if category not in SERVICE_CATEGORIES:
        raise InvalidRequest(f"category must be one of {SERVICE_CATEGORIES}")
    wanted = set(user_ids)
    members = set(session.execute(select(Membership.user_id).where(
        Membership.organization_id == ctx.organization_id, Membership.status == "active",
        Membership.user_id.in_(wanted))).scalars()) if wanted else set()
    if wanted - members:
        raise NotFound("Some accounts are not active in this spa", code="lead_not_member")
    current = {lead.user_id: lead for lead in session.execute(select(CategoryLead).where(
        CategoryLead.organization_id == ctx.organization_id, CategoryLead.category == category)).scalars()}
    for user_id, lead in current.items():
        if user_id not in wanted:
            session.delete(lead)
    for user_id in wanted - current.keys():
        session.add(CategoryLead(organization_id=ctx.organization_id, category=category, user_id=user_id))
    session.commit()
    return list_leads(session, ctx)


def my_categories(session: Session, ctx: TenantContext) -> set[str] | None:
    """Categories this user may assign; None = all of them (the front desk, managers, a team leader without a
    category of their own: their team is the limit then)."""
    reach = permissions.people(session, ctx, "bookings")
    if reach.everyone and permissions.has(session, ctx, "bookings.assign"):
        return None
    query = select(CategoryLead.category).where(
        CategoryLead.organization_id == ctx.organization_id, CategoryLead.user_id == ctx.user_id)
    query = query.where(ctx.only_or_shared(CategoryLead.branch_id))
    found = set(session.execute(query).scalars())
    return None if not found and reach.kind == "team" and permissions.leads_team(session, ctx.employee_id) else found


def _team(session: Session, ctx: TenantContext) -> frozenset[str] | None:
    """A team leader gives work to their own team only; None: whoever is qualified."""
    reach = permissions.people(session, ctx, "bookings")
    return reach.employee_ids if reach.kind in ("team", "department") else None


def _check_lead(session: Session, ctx: TenantContext, booking: Booking) -> Service:
    service = session.get(Service, booking.service_id)
    allowed = my_categories(session, ctx)
    if allowed is not None and service.category not in allowed:
        raise Forbidden("You do not lead this category", code="not_category_lead")
    ctx.check_branch(booking.branch_id)
    team = _team(session, ctx)
    if team is not None and booking.employee_id not in team:
        raise Forbidden("This booking belongs to another team", code="not_your_team")
    return service


# --------------------------------------------------------------------------- the queue


def queue(session: Session, ctx: TenantContext, *, branch_id: str, day: date | None = None) -> dict:
    """What needs a decision, and every booking still to come on ``day`` (today if not given) with who does it."""
    ctx = permissions.require(session, ctx, "bookings.assign")
    branch = load_branch(session, ctx, branch_id)
    allowed = my_categories(session, ctx)
    if allowed is not None and not allowed:
        raise Forbidden("You do not lead any category", code="not_category_lead")
    now = timeutil.now()
    query = (select(Booking, Service).join(Service, Service.id == Booking.service_id)
             .where(Booking.organization_id == ctx.organization_id, Booking.branch_id == branch.id,
                    Booking.status.in_(("held", "confirmed")), Booking.start_at > now))
    if allowed is not None:
        query = query.where(Service.category.in_(allowed))
    team = _team(session, ctx)
    if team is not None:
        query = query.where(Booking.employee_id.in_(team))
    to_assign = session.execute(query.where(Booking.needs_assignment.is_(True))
                                .order_by(Booking.start_at)).all()
    unaccepted = session.execute(query.where(
        Booking.needs_assignment.is_(False), Booking.status == "confirmed", Booking.accepted_at.is_(None),
        Booking.start_at < now + timedelta(hours=UNACCEPTED_WINDOW_HOURS)).order_by(Booking.start_at)).all()
    day = day or timeutil.local_today(branch.timezone)
    day_start, day_end = timeutil.day_bounds(day, branch.timezone)
    planned = session.execute(query.where(Booking.start_at >= day_start, Booking.start_at < day_end)
                              .order_by(Booking.start_at)).all()
    rows = [b for b, _ in to_assign] + [b for b, _ in unaccepted] + [b for b, _ in planned]
    customers = customer_records.names(session, ctx, [b.customer_id for b in rows], at_the_desk=True)
    employees = dict(session.execute(select(Employee.id, Employee.full_name).where(
        Employee.id.in_({b.employee_id for b in rows}))).all()) if rows else {}

    def item(b: Booking, s: Service) -> dict:
        return {"id": b.id, "start_at": b.start_at, "end_at": b.end_at, "status": b.status, "channel": b.channel,
                "service_id": s.id, "service_name": s.name, "category": s.category,
                "customer_name": customers.get(b.customer_id), "employee_id": b.employee_id,
                "employee_name": employees.get(b.employee_id), "note": b.note, "version": b.version,
                "accepted_at": b.accepted_at, "needs_assignment": b.needs_assignment}

    return {
        "categories": None if allowed is None else sorted(allowed),
        "to_assign": [item(b, s) for b, s in to_assign],
        "not_accepted": [item(b, s) for b, s in unaccepted],
        "window_hours": UNACCEPTED_WINDOW_HOURS,
        "day": day,
        "planned": [item(b, s) for b, s in planned],
    }


def candidates(session: Session, ctx: TenantContext, booking_id: str) -> list[dict]:
    """Staff qualified for the service and free at the booking's time (the current one first)."""
    ctx = permissions.require(session, ctx, "bookings.assign")
    booking = session.get(Booking, booking_id)
    if booking is None or booking.organization_id != ctx.organization_id:
        raise NotFound("Booking not found")
    service = _check_lead(session, ctx, booking)
    team = _team(session, ctx)
    free = [e for e in bookings.free_performers(session, booking, service) if team is None or e.id in team]
    branch = session.get(Branch, booking.branch_id)
    local_day = booking.start_at.astimezone(timeutil.zone(branch.timezone)).date()
    start, end = timeutil.day_bounds(local_day, branch.timezone)
    load: dict[str, int] = {}
    if free:
        for employee_id, s, e in session.execute(select(Booking.employee_id, Booking.start_at, Booking.end_at).where(
                Booking.employee_id.in_([e.id for e in free]), Booking.id != booking.id,
                Booking.status.in_(ACTIVE_STATUSES), Booking.start_at >= start, Booking.start_at < end)):
            load[employee_id] = load.get(employee_id, 0) + int((e - s).total_seconds() // 60)
    rows = [{"id": e.id, "full_name": e.full_name, "current": e.id == booking.employee_id,
             "day_minutes": load.get(e.id, 0)} for e in free]
    # The person picked now first, then the least busy that day.
    return sorted(rows, key=lambda r: (not r["current"], r["day_minutes"], r["full_name"]))


def assign(session: Session, ctx: TenantContext, booking_id: str, *, employee_id: str, expected_version: int) -> Booking:
    """Keep the person the system picked (same ``employee_id``) or give the booking to someone else."""
    ctx = permissions.require(session, ctx, "bookings.assign")
    booking = session.get(Booking, booking_id)
    if booking is None or booking.organization_id != ctx.organization_id:
        raise NotFound("Booking not found")
    _check_lead(session, ctx, booking)
    if booking.status not in ("held", "confirmed"):
        raise Conflict(f"Cannot assign a {booking.status} booking", code="invalid_transition")
    if booking.version != expected_version:
        raise Conflict("The booking was changed by someone else; reload and try again", code="version_mismatch",
                       details={"current_version": booking.version})
    if employee_id == booking.employee_id:
        booking.needs_assignment = False
        booking.version += 1
        booking.updated_at = timeutil.now()
        bookings.record_event(session, booking, ctx, "assignment_kept", employee_id=employee_id)
        performer = session.get(Employee, employee_id)
        notifications.notify(session, booking, {performer.user_id if performer else None}, "assigned",
                             "Đã chốt bạn làm: ", skip=ctx.user_id)
        session.commit()
        return booking
    team = _team(session, ctx)
    if team is not None and employee_id not in team:
        raise Forbidden("You give work to your own team only", code="not_your_team")
    booking = bookings.reschedule(session, ctx, booking.id, expected_version=expected_version,
                                  start_at=booking.start_at, employee_id=employee_id, why="assigned")
    booking.needs_assignment = False
    session.commit()
    return booking


# --------------------------------------------------------------------------- the performer


def accept(session: Session, ctx: TenantContext, booking_id: str) -> Booking:
    """The performer confirms they have seen their booking ("Đã nhận việc")."""
    ctx = permissions.require(session, ctx, "bookings.view")
    booking = session.get(Booking, booking_id)
    if booking is None or booking.organization_id != ctx.organization_id:
        raise NotFound("Booking not found")
    if ctx.employee_id is None or booking.employee_id != ctx.employee_id:
        raise Forbidden("Only the person doing this booking can accept it", code="not_your_booking")
    if booking.status not in ACTIVE_STATUSES:
        raise Conflict(f"Cannot accept a {booking.status} booking", code="invalid_transition")
    if booking.accepted_at is None:
        booking.accepted_at = timeutil.now()
        bookings.record_event(session, booking, ctx, "accepted")
        session.commit()
    return booking
