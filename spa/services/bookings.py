"""Booking engine: availability search, holds, confirmation, reschedule and status flow.

Adapted from the interview project's scheduling service:

* every write takes the ``ScheduleLock`` rows of the spa's branches first, so conflict checks
  and inserts are serialized (PostgreSQL row lock / SQLite write lock), also for staff working at several;
* a booking occupies ``BookingReservation`` rows for its employee, customer and
  each required resource; a conflict is an overlapping active reservation;
* ``idempotency_key`` makes retries (network errors, AI agent replays) safe;
* ``version`` guards reschedules against concurrent edits.

Availability search and booking creation share one ``_Planner`` so the slots
shown to a customer are exactly the slots the engine will accept.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import and_, delete, not_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.db import new_id
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import (
    Booking,
    BookingEvent,
    BookingReservation,
    Branch,
    Customer,
    Employee,
    EmployeeSkill,
    Resource,
    ScheduleLock,
    Service,
    Shift,
    User,
)
from spa.models.booking import ACTIVE_STATUSES, BOOKING_CHANNELS
from spa.services import booking_team, business_models, commissions, crm, hours, notifications, permissions, workplaces
from spa.services.catalog import required_resource_types
from spa.tenancy import TenantContext, load_branch

TRANSITIONS: dict[str, set[str]] = {
    "held": {"confirmed", "cancelled", "expired"},
    "confirmed": {"checked_in", "cancelled", "no_show"},
    "checked_in": {"completed"},
    "completed": set(),
    "cancelled": set(),
    "no_show": set(),
    "expired": set(),
}
TEAM_DEPARTMENTS = ("doctor", "technician", "assistant")  # who can be added to a visit besides its main person
RELEASING_STATUSES = {"cancelled", "completed", "no_show", "expired"}


# --------------------------------------------------------------------------- helpers


def _active_reservation_filter(now: datetime):
    """Reservations of bookings that still block time (expired holds do not)."""
    return and_(
        Booking.status.in_(ACTIVE_STATUSES),
        not_(and_(Booking.status == "held", Booking.hold_expires_at <= now)),
    )


def effective_status(booking: Booking, now: datetime | None = None) -> str:
    now = now or timeutil.now()
    if booking.status == "held" and booking.hold_expires_at is not None and booking.hold_expires_at <= now:
        return "expired"
    return booking.status


def _busy(
    session: Session,
    organization_id: str,
    kind: str,
    keys: list[str],
    start: datetime,
    end: datetime,
    now: datetime,
    exclude_booking_id: str | None,
    visits_only: bool = False,
) -> dict[str, list[tuple[datetime, datetime]]]:
    """When each person / room is taken; ``visits_only``: without the cleaning time kept after each visit."""
    if not keys:
        return {}
    times = (Booking.start_at, Booking.end_at) if visits_only else (BookingReservation.start_at, BookingReservation.end_at)
    query = (
        select(BookingReservation.key, *times)
        .join(Booking, Booking.id == BookingReservation.booking_id)
        .where(
            BookingReservation.organization_id == organization_id,
            BookingReservation.kind == kind,
            BookingReservation.key.in_(keys),
            BookingReservation.start_at < end,
            BookingReservation.end_at > start,
            _active_reservation_filter(now),
        )
    )
    if exclude_booking_id:
        query = query.where(BookingReservation.booking_id != exclude_booking_id)
    result: dict[str, list[tuple[datetime, datetime]]] = defaultdict(list)
    for key, s, e in session.execute(query):
        result[key].append((s, e))
    return result


def _free(intervals: list[tuple[datetime, datetime]], start: datetime, end: datetime) -> bool:
    return all(not (s < end and e > start) for s, e in intervals)


def _qualified_employees(session: Session, organization_id: str, branch_id: str, service_id: str) -> list[Employee]:
    return list(
        session.execute(
            select(Employee)
            .join(EmployeeSkill, EmployeeSkill.employee_id == Employee.id)
            .where(
                Employee.organization_id == organization_id,
                workplaces.works_at(branch_id),
                Employee.is_active.is_(True),
                EmployeeSkill.service_id == service_id,
            )
            .order_by(Employee.full_name)
        ).scalars()
    )


@dataclass
class _Choice:
    employee: Employee
    resources: dict[str, str]  # resource_type -> resource_id


@dataclass
class _Planner:
    """Snapshot of shifts and reservations for one service over a time window.

    ``back_to_back``: the front desk books one customer right after another; only the visits themselves must not
    overlap, not the cleaning time between them.
    """

    session: Session
    organization_id: str
    branch_id: str
    service: Service
    employees: list[Employee]
    window_start: datetime
    window_end: datetime
    now: datetime
    customer_id: str | None = None
    exclude_booking_id: str | None = None
    back_to_back: bool = False
    helper_ids: list[str] = field(default_factory=list)  # who else works on it: must be free too, never the main person
    shifts: dict[str, list[tuple[datetime, datetime]]] = field(init=False)
    employee_busy: dict[str, list[tuple[datetime, datetime]]] = field(init=False)
    resources_by_type: dict[str, list[Resource]] = field(init=False)
    resource_busy: dict[str, list[tuple[datetime, datetime]]] = field(init=False)
    customer_busy: list[tuple[datetime, datetime]] = field(init=False)
    required_types: list[str] = field(init=False)

    def __post_init__(self) -> None:
        self.duration = timedelta(minutes=self.service.duration_minutes)
        self.buffer = timedelta(minutes=self.service.buffer_minutes)
        span_end = self.window_end + self.duration + self.buffer
        employee_ids = list({*(e.id for e in self.employees), *self.helper_ids})
        self.shifts = defaultdict(list)
        if employee_ids:
            for employee_id, s, e in self.session.execute(
                select(Shift.employee_id, Shift.start_at, Shift.end_at).where(
                    Shift.employee_id.in_(employee_ids),
                    Shift.branch_id == self.branch_id,  # on shift at another branch: not here
                    Shift.status == "planned",
                    Shift.start_at < span_end,
                    Shift.end_at > self.window_start,
                )
            ):
                self.shifts[employee_id].append((s, e))
        args = (self.window_start, span_end, self.now, self.exclude_booking_id)
        self.employee_busy = _busy(self.session, self.organization_id, "employee", employee_ids, *args,
                                   visits_only=self.back_to_back)
        self.required_types = required_resource_types(self.session, self.service.id)
        self.resources_by_type = defaultdict(list)
        if self.required_types:
            for resource in self.session.execute(
                select(Resource)
                .where(
                    Resource.branch_id == self.branch_id,
                    Resource.is_active.is_(True),
                    Resource.resource_type.in_(self.required_types),
                )
                .order_by(Resource.name)
            ).scalars():
                self.resources_by_type[resource.resource_type].append(resource)
        resource_ids = [r.id for rs in self.resources_by_type.values() for r in rs]
        self.resource_busy = _busy(self.session, self.organization_id, "resource", resource_ids, *args,
                                   visits_only=self.back_to_back)
        self.uncleaned = (_busy(self.session, self.organization_id, "resource", resource_ids, *args)
                          if self.back_to_back else {})
        self.branch = self.session.get(Branch, self.branch_id)
        self.customer_busy = (
            _busy(self.session, self.organization_id, "customer", [self.customer_id], *args).get(self.customer_id, [])
            if self.customer_id
            else []
        )

    def booked_minutes(self, employee_id: str) -> int:
        return sum(int((e - s).total_seconds() // 60) for s, e in self.employee_busy.get(employee_id, []))

    def on_shift(self, employee_id: str, start: datetime) -> bool:
        end = start + self.duration
        return any(s <= start and e >= end for s, e in self.shifts.get(employee_id, []))

    def busy_helpers(self, start: datetime, end: datetime) -> list[str]:
        return [e for e in self.helper_ids if not _free(self.employee_busy.get(e, []), start, end)]

    def plan(self, start: datetime, employee_id: str | None = None) -> tuple[_Choice | None, str]:
        """Best assignment for a booking starting at ``start``, or (None, reason)."""
        end = start + self.duration
        block_end = end if self.back_to_back else end + self.buffer
        if not hours.is_open(self.branch, start, end):
            return None, "outside_opening_hours"
        if not _free(self.customer_busy, start, end):
            return None, "customer_busy"
        resources: dict[str, str] = {}
        for resource_type in self.required_types:
            free = [r for r in self.resources_by_type.get(resource_type, []) if _free(self.resource_busy.get(r.id, []), start, block_end)]
            if not free:
                return None, "resource_unavailable"
            # A room already cleaned first, when bookings follow each other closely.
            free.sort(key=lambda r: not _free(self.uncleaned.get(r.id, []), start, end + self.buffer))
            resources[resource_type] = free[0].id
        if self.busy_helpers(start, block_end):
            return None, "helper_busy"
        candidates = [e for e in self.employees if e.id not in self.helper_ids and employee_id in (None, e.id)]
        on_shift = [e for e in candidates if self.on_shift(e.id, start)]
        if not on_shift:
            return None, "employee_not_on_shift"
        free_staff = [e for e in on_shift if _free(self.employee_busy.get(e.id, []), start, block_end)]
        if not free_staff:
            return None, "employee_busy"
        # Spread work evenly: the least-booked qualified employee gets the customer.
        chosen = min(free_staff, key=lambda e: (self.booked_minutes(e.id), e.full_name))
        return _Choice(employee=chosen, resources=resources), "ok"


def _lock_branch(session: Session, branch_id: str) -> None:
    """All the branches of the spa, always in the same order: staff and customers go to more than one."""
    home = select(Branch.organization_id).where(Branch.id == branch_id).scalar_subquery()
    for one in session.execute(select(Branch.id).where(Branch.organization_id == home).order_by(Branch.id)).scalars().all():
        changed = session.execute(
            update(ScheduleLock).where(ScheduleLock.branch_id == one).values(generation=ScheduleLock.generation + 1)
        )
        if changed.rowcount != 1 and one == branch_id:
            raise RuntimeError("schedule lock row is missing for branch; was it created by setup?")


def _event(session: Session, booking: Booking, ctx: TenantContext | None, event_type: str, **details) -> None:
    session.add(
        BookingEvent(
            organization_id=booking.organization_id,
            booking_id=booking.id,
            actor_user_id=ctx.user_id if ctx else None,
            event_type=event_type,
            details_json=json.dumps(details, default=str, sort_keys=True),
        )
    )
    notifications.on_booking_event(session, booking, ctx, event_type, details)
    crm.on_booking_event(session, booking, event_type)


def _release(session: Session, booking_id: str) -> None:
    session.execute(delete(BookingReservation).where(BookingReservation.booking_id == booking_id))


def _expire_holds(session: Session, branch_id: str, now: datetime) -> None:
    stale = session.execute(
        select(Booking).where(
            Booking.branch_id == branch_id,
            Booking.status == "held",
            Booking.hold_expires_at <= now,
        )
    ).scalars().all()
    for booking in stale:
        booking.status = "expired"
        booking.version += 1
        booking.updated_at = now
        _release(session, booking.id)
        _event(session, booking, None, "hold_expired")


def expire_stale_holds(session: Session, branch_id: str) -> None:
    """Job entry point (Celery beat later): expire holds whose time ran out."""
    _lock_branch(session, branch_id)
    _expire_holds(session, branch_id, timeutil.now())
    session.commit()


def _reserve(session: Session, booking: Booking, choice: _Choice, helper_ids: list[str]) -> None:
    rows = [
        BookingReservation(organization_id=booking.organization_id, booking_id=booking.id, kind="employee",
                           key=choice.employee.id, start_at=booking.start_at, end_at=booking.block_end_at),
        BookingReservation(organization_id=booking.organization_id, booking_id=booking.id, kind="customer",
                           key=booking.customer_id, start_at=booking.start_at, end_at=booking.end_at),
    ]
    rows += [
        BookingReservation(organization_id=booking.organization_id, booking_id=booking.id, kind="resource",
                           key=resource_id, start_at=booking.start_at, end_at=booking.block_end_at)
        for resource_id in choice.resources.values()
    ]
    rows += [_helper_time(booking, employee_id) for employee_id in helper_ids]
    session.add_all(rows)


def _helper_time(booking: Booking, employee_id: str) -> BookingReservation:
    return BookingReservation(organization_id=booking.organization_id, booking_id=booking.id, kind="employee",
                              key=employee_id, start_at=booking.start_at, end_at=booking.block_end_at)


def _helper_conflict(session: Session, employee_ids: list[str]) -> Conflict:
    names = ", ".join(session.execute(select(Employee.full_name).where(Employee.id.in_(employee_ids))
                                      .order_by(Employee.full_name)).scalars())
    return Conflict("Somebody helping on this visit is busy at this time", code="helper_busy", details={"employees": names})


def sync_team(session: Session, ctx: TenantContext | None, booking: Booking) -> None:
    """After the people of a visit still to come were changed: take the time of those added (refused if they are with
    another customer then), give back the time of those removed. Does not commit."""
    if booking.status not in ACTIVE_STATUSES:
        return
    session.flush()
    _lock_branch(session, booking.branch_id)
    now = timeutil.now()
    rows = session.execute(select(BookingReservation).where(
        BookingReservation.booking_id == booking.id, BookingReservation.kind == "employee")).scalars().all()
    wanted = booking_team.ids_of(session, booking)
    kept = {r.key for r in rows}
    added = [e for e in wanted if e not in kept]
    if added and booking.end_at > now:
        busy = _busy(session, booking.organization_id, "employee", added, booking.start_at, booking.end_at, now, booking.id,
                     visits_only=True)
        taken = [e for e in added if not _free(busy.get(e, []), booking.start_at, booking.end_at)]
        if taken:
            refusal = _helper_conflict(session, taken)
            session.rollback()
            raise refusal
    for row in rows:
        if row.key != booking.employee_id and row.key not in wanted:
            session.delete(row)
    session.add_all([_helper_time(booking, e) for e in added])
    if added and booking.end_at > now:
        notifications.notify_helpers(session, booking, added, ctx.user_id if ctx else None)


def _check_start(start: datetime, now: datetime) -> datetime:
    start = timeutil.require_aware(start, "start_at")
    if start < now + timedelta(minutes=settings.BOOKING_MIN_LEAD_MINUTES):
        raise InvalidRequest("Start time is in the past or too soon", code="start_too_soon")
    if start > now + timedelta(days=settings.BOOKING_MAX_HORIZON_DAYS):
        raise InvalidRequest("Start time is too far in the future", code="start_too_far")
    return start


_REASON_MESSAGES = {
    "outside_opening_hours": "The branch is closed at this time",
    "customer_busy": "The customer already has another booking at this time",
    "resource_unavailable": "No free room/equipment for this service at this time",
    "employee_not_on_shift": "No qualified employee is on shift at this time",
    "employee_busy": "The employee is busy at this time",
    "helper_busy": "Somebody helping on this visit is busy at this time",
}


def _load_refs(session: Session, ctx: TenantContext, branch_id: str, service_id: str, customer_id: str) -> tuple[Branch, Service, Customer]:
    branch = load_branch(session, ctx, branch_id)
    service = session.get(Service, service_id)
    if service is None or service.organization_id != ctx.organization_id or not service.is_active:
        raise NotFound("Service not found")
    business_models.check_service_at_branch(branch, service)
    customer = session.get(Customer, customer_id)
    if customer is None or customer.organization_id != ctx.organization_id or customer.deleted_at is not None:
        raise NotFound("Customer not found")
    return branch, service, customer


def _get_booking(session: Session, ctx: TenantContext, booking_id: str) -> Booking:
    booking = session.get(Booking, booking_id)
    if booking is None or booking.organization_id != ctx.organization_id:
        raise NotFound("Booking not found")
    ctx.check_branch(booking.branch_id)
    return booking


# --------------------------------------------------------------------------- availability


def find_slots(
    session: Session,
    ctx: TenantContext,
    *,
    branch_id: str,
    service_id: str,
    day: date,
    employee_id: str | None = None,
    customer_id: str | None = None,
    exclude_booking_id: str | None = None,
) -> list[dict]:
    """Free start times on a branch-local day, each with the employees who could take it."""
    ctx = permissions.require(session, ctx, "bookings.view")
    branch = load_branch(session, ctx, branch_id)
    service = session.get(Service, service_id)
    if service is None or service.organization_id != ctx.organization_id or not service.is_active:
        raise NotFound("Service not found")
    business_models.check_service_at_branch(branch, service)
    now = timeutil.now()
    employees = _qualified_employees(session, ctx.organization_id, branch_id, service_id)
    if employee_id:
        employees = [e for e in employees if e.id == employee_id]
    day_start, day_end = timeutil.day_bounds(day, branch.timezone)
    planner = _Planner(session, ctx.organization_id, branch_id, service, employees, day_start, day_end, now, customer_id,
                       exclude_booking_id=exclude_booking_id)
    earliest = now + timedelta(minutes=settings.BOOKING_MIN_LEAD_MINUTES)
    step = timedelta(minutes=settings.BOOKING_SLOT_STEP_MINUTES)

    slots: dict[datetime, list[Employee]] = defaultdict(list)
    for employee in employees:
        for shift_start, shift_end in planner.shifts.get(employee.id, []):
            # Align candidate starts to the step grid counted from local midnight.
            offset = (max(shift_start, day_start) - day_start) % step
            start = max(shift_start, day_start) + ((step - offset) % step)
            while start < day_end and start + planner.duration <= shift_end:
                if start >= earliest:
                    choice, _ = planner.plan(start, employee.id)
                    if choice is not None:
                        slots[start].append(employee)
                start += step
    return [
        {
            "start_at": start,
            "end_at": start + planner.duration,
            "employees": [{"id": e.id, "full_name": e.full_name} for e in sorted(staff, key=lambda e: e.full_name)],
        }
        for start, staff in sorted(slots.items())
    ]


def day_hours(session: Session, ctx: TenantContext, *, branch_id: str, service_id: str, day: date,
              customer_id: str | None = None, helper_ids: list[str] | None = None) -> dict:
    """The day in one-hour boxes (8-9h, 9-10h…) for each person trained for the service, for the booking dialog.

    An hour in which the person already has a customer is ``booked``. In the others the visit starts as early in the
    hour as possible (on the hour, unless the shift starts later or part of the hour is gone). ``free`` is what
    ``create_booking`` takes, with ``back_to_back`` when there is no time to clean before the next or after the last
    customer: the front desk may do that, the app and the chat never offer it. Otherwise the reason is given: past,
    off_shift, closed, no_room, customer_busy, helper_busy or too_short (the visit does not fit before the next customer
    or the end of the shift). ``helper_ids``: who else works on it, and has to be free as well. ``team``: whom to choose
    them from.
    """
    ctx = permissions.require(session, ctx, "bookings.add")
    branch = load_branch(session, ctx, branch_id)
    service = session.get(Service, service_id)
    if service is None or service.organization_id != ctx.organization_id or not service.is_active:
        raise NotFound("Service not found")
    business_models.check_service_at_branch(branch, service)
    now = timeutil.now()
    employees = _qualified_employees(session, ctx.organization_id, branch_id, service_id)
    day_start, day_end = timeutil.day_bounds(day, branch.timezone)
    planner, close = (_Planner(session, ctx.organization_id, branch_id, service, employees, day_start, day_end, now,
                               customer_id, back_to_back=tight, helper_ids=list(helper_ids or [])) for tight in (False, True))
    earliest = now + timedelta(minutes=settings.BOOKING_MIN_LEAD_MINUTES)
    latest = now + timedelta(days=settings.BOOKING_MAX_HORIZON_DAYS)
    step, hour = timedelta(minutes=settings.BOOKING_SLOT_STEP_MINUTES), timedelta(hours=1)
    visits: dict[str, list[tuple[datetime, datetime]]] = defaultdict(list)  # without the cleaning time after them
    for employee_id, s, e in session.execute(select(Booking.employee_id, Booking.start_at, Booking.end_at).where(
            Booking.employee_id.in_([e.id for e in employees]), Booking.start_at < day_end, Booking.end_at > day_start,
            or_(Booking.status == "completed", _active_reservation_filter(now)))):
        visits[employee_id].append((s, e))
    for employee_id, s, e in session.execute(  # the visits they help with
            select(BookingReservation.key, Booking.start_at, Booking.end_at)
            .join(Booking, Booking.id == BookingReservation.booking_id).where(
                BookingReservation.kind == "employee", BookingReservation.key.in_([e.id for e in employees]),
                BookingReservation.key != Booking.employee_id, Booking.start_at < day_end, Booking.end_at > day_start,
                _active_reservation_filter(now))):
        visits[employee_id].append((s, e))
    team = session.execute(select(Employee).where(
        Employee.organization_id == ctx.organization_id, workplaces.works_at(branch_id), Employee.is_active.is_(True),
        Employee.department.in_(TEAM_DEPARTMENTS)).order_by(Employee.full_name)).scalars().all()
    with_shift = set(session.execute(select(Shift.employee_id).where(
        Shift.employee_id.in_([e.id for e in team]), Shift.branch_id == branch_id, Shift.status == "planned", Shift.start_at < day_end,
        Shift.end_at > day_start)).scalars())

    def box(employee: Employee, start: datetime) -> dict:
        end = start + hour
        if not _free(visits[employee.id], start, end):
            return {"state": "booked"}
        if end <= earliest:
            return {"state": "past"}
        if start > latest:
            return {"state": "too_far"}
        if not any(s < end and e > start for s, e in planner.shifts.get(employee.id, [])):
            return {"state": "off_shift"}
        reasons = []
        at = start
        while at < end:
            if at >= earliest:
                if planner.plan(at, employee.id)[0] is not None:
                    return {"state": "free", "start_at": at, "end_at": at + planner.duration, "back_to_back": False}
                choice, reason = close.plan(at, employee.id)
                if choice is not None:
                    return {"state": "free", "start_at": at, "end_at": at + planner.duration, "back_to_back": True}
                reasons.append(reason)
            at += step
        last = reasons[-1] if reasons else "past"
        return {"state": {"outside_opening_hours": "closed", "resource_unavailable": "no_room",
                          "customer_busy": "customer_busy", "helper_busy": "helper_busy", "past": "past"}.get(last, "too_short")}

    # The hours shown: when the branch is open, else from the first to the last shift, else 8:00-20:00.
    spans = [(int(a[:2]), int(b[:2]) + (b[3:] != "00")) for a, b in (hours.parse(branch) or {}).get(str(day.weekday()), [])]
    zone = timeutil.zone(branch.timezone)
    if not spans:
        for rows in planner.shifts.values():
            for s, e in rows:
                a, b = max(s, day_start).astimezone(zone), (min(e, day_end) - timedelta(minutes=1)).astimezone(zone)
                spans.append((a.hour, b.hour + 1))
    first, last_hour = (min(a for a, _ in spans), max(b for _, b in spans)) if spans else (8, 20)
    return {
        "day": day, "duration_minutes": service.duration_minutes, "buffer_minutes": service.buffer_minutes,
        "employees": [{"id": e.id, "full_name": e.full_name, "on_shift": bool(planner.shifts.get(e.id)),
                       "bookings": len(visits[e.id])} for e in employees],
        "team": [{"id": e.id, "full_name": e.full_name, "department": e.department, "on_shift": e.id in with_shift} for e in team],
        "hours": [{"hour": h, "people": {e.id: box(e, day_start + h * hour) for e in employees}}
                  for h in range(first, last_hour)],
    }


# --------------------------------------------------------------------------- create


def _fingerprint(**fields) -> str:
    canonical = json.dumps(fields, default=str, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _replay(session: Session, ctx: TenantContext, idempotency_key: str, fingerprint: str) -> Booking | None:
    existing = session.execute(
        select(Booking).where(Booking.organization_id == ctx.organization_id, Booking.idempotency_key == idempotency_key)
    ).scalar_one_or_none()
    if existing is None:
        return None
    if existing.request_fingerprint != fingerprint:
        raise Conflict("idempotency_key was already used for a different booking", code="idempotency_key_reused")
    return existing


def create_booking(
    session: Session,
    ctx: TenantContext,
    *,
    branch_id: str,
    customer_id: str,
    service_id: str,
    start_at: datetime,
    idempotency_key: str,
    employee_id: str | None = None,
    hold: bool = False,
    channel: str = "other",
    sales_employee_id: str | None = None,
    note: str | None = None,
    conversation_id: str | None = None,
    back_to_back: bool = False,
    helpers: list[dict] | None = None,
    price_vnd: int | None = None,
) -> tuple[Booking, bool]:
    """Create a booking (confirmed, or a short ``held`` reservation). Returns (booking, created).

    ``back_to_back``: the front desk picked this hour knowing there is no cleaning time before or after it. Visits
    themselves never overlap. ``helpers``: [{employee_id, role}], the other doctors or technicians ("performer") and the
    assistants ("assistant") working on it; they must be free, a shift is not asked of them.
    ``price_vnd``: agreed with the customer, for a service without a fixed price; it can also be entered later."""
    ctx = permissions.require(session, ctx, "bookings.add")
    if channel not in BOOKING_CHANNELS:
        raise InvalidRequest(f"channel must be one of {BOOKING_CHANNELS}")
    start_at = timeutil.require_aware(start_at, "start_at")
    if sales_employee_id is None and ctx.role == "telesale":  # the sale is credited to who made it
        sales_employee_id = ctx.employee_id
    fingerprint = _fingerprint(
        branch_id=branch_id, customer_id=customer_id, service_id=service_id, start_at=start_at.isoformat(),
        employee_id=employee_id, hold=hold, channel=channel, sales_employee_id=sales_employee_id,
        **({"helpers": sorted((h["employee_id"], h["role"]) for h in helpers)} if helpers else {}),
        **({"price_vnd": price_vnd} if price_vnd is not None else {}),
    )
    replay = _replay(session, ctx, idempotency_key, fingerprint)
    if replay is not None:
        return replay, False

    _, service, customer = _load_refs(session, ctx, branch_id, service_id, customer_id)
    if sales_employee_id is not None:
        seller = session.get(Employee, sales_employee_id)
        if seller is None or seller.organization_id != ctx.organization_id:
            raise NotFound("Sales employee not found")
    price = _price(service, price_vnd)
    team = booking_team.check(session, ctx.organization_id, employee_id, helpers or [])
    team_ids = [e for e, _ in team]
    now = timeutil.now()
    start_at = _check_start(start_at, now)

    qualified = _qualified_employees(session, ctx.organization_id, branch_id, service_id)
    if employee_id is not None and employee_id not in {e.id for e in qualified}:
        raise InvalidRequest("This employee is not qualified for the service", code="employee_not_qualified")

    _lock_branch(session, branch_id)
    _expire_holds(session, branch_id, now)
    replay = _replay(session, ctx, idempotency_key, fingerprint)
    if replay is not None:
        session.commit()
        return replay, False

    end_at = start_at + timedelta(minutes=service.duration_minutes)
    planner = _Planner(session, ctx.organization_id, branch_id, service, qualified, start_at, end_at, now, customer.id,
                       helper_ids=team_ids)
    choice, reason = planner.plan(start_at, employee_id)
    if choice is None and back_to_back and employee_id is not None and ctx.user_id is not None:
        choice, reason = _Planner(session, ctx.organization_id, branch_id, service, qualified, start_at, end_at, now,
                                  customer.id, back_to_back=True, helper_ids=team_ids).plan(start_at, employee_id)
    if choice is None:
        taken = planner.busy_helpers(start_at, end_at) if reason == "helper_busy" else []
        refusal = _helper_conflict(session, taken) if taken else None
        session.rollback()
        if refusal is not None:
            raise refusal
        raise Conflict(_REASON_MESSAGES[reason], code=reason)

    booking = Booking(
        organization_id=ctx.organization_id,
        branch_id=branch_id,
        customer_id=customer.id,
        service_id=service.id,
        employee_id=choice.employee.id,
        start_at=start_at,
        end_at=end_at,
        block_end_at=end_at + timedelta(minutes=service.buffer_minutes),
        status="held" if hold else "confirmed",
        hold_expires_at=now + timedelta(minutes=settings.BOOKING_HOLD_MINUTES) if hold else None,
        channel=channel,
        sales_employee_id=sales_employee_id,
        price_vnd=price,
        idempotency_key=idempotency_key,
        request_fingerprint=fingerprint,
        note=note,
        created_by_user_id=ctx.user_id,
        conversation_id=conversation_id,
        # The customer booked "anyone" themself (app, AI chat): a category lead checks the pick.
        needs_assignment=employee_id is None and ctx.user_id is None,
        created_at=now,
        updated_at=now,
    )
    session.add(booking)
    try:
        session.flush()
        booking_team.write(session, booking, team)
        _reserve(session, booking, choice, team_ids)
        _event(session, booking, ctx, "created", status=booking.status, employee_id=choice.employee.id,
               resources=choice.resources, channel=channel)
        from spa.services import customers as customer_records

        customer_records.mark_status_from_booking(session, booking.customer_id, "booked")
        if customer.branch_id is None:
            customer.branch_id = booking.branch_id  # the first branch they book at becomes their branch
        session.commit()
    except IntegrityError:
        # A concurrent request with the same idempotency key won the race.
        session.rollback()
        replay = _replay(session, ctx, idempotency_key, fingerprint)
        if replay is None:
            raise
        return replay, False
    return booking, True


# --------------------------------------------------------------------------- changes


def _locked_booking(session: Session, ctx: TenantContext, booking_id: str, now: datetime) -> Booking:
    booking = _get_booking(session, ctx, booking_id)
    _lock_branch(session, booking.branch_id)
    _expire_holds(session, booking.branch_id, now)
    session.refresh(booking)
    return booking


def _check_version(booking: Booking, expected_version: int | None) -> None:
    if expected_version is not None and booking.version != expected_version:
        raise Conflict(
            "The booking was changed by someone else; reload and try again",
            code="version_mismatch",
            details={"current_version": booking.version},
        )


def _transition(
    session: Session,
    ctx: TenantContext,
    booking_id: str,
    target: str,
    *,
    expected_version: int | None,
    now: datetime,
    **details,
) -> Booking:
    booking = _locked_booking(session, ctx, booking_id, now)
    try:
        _check_version(booking, expected_version)
        if target not in TRANSITIONS[booking.status]:
            code = "hold_expired" if booking.status == "expired" else "invalid_transition"
            raise Conflict(f"Cannot change a {booking.status} booking to {target}", code=code)
    except Conflict:
        session.commit()  # keep hold expiries done above
        raise
    previous = booking.status
    booking.status = target
    booking.version += 1
    booking.updated_at = now
    if target == "confirmed":
        booking.hold_expires_at = None
    if target in RELEASING_STATUSES:
        _release(session, booking.id)
    _event(session, booking, ctx, target, previous=previous, **details)
    session.commit()
    return booking


def confirm(session: Session, ctx: TenantContext, booking_id: str, expected_version: int | None = None) -> Booking:
    ctx = permissions.require(session, ctx, "bookings.confirm")
    return _transition(session, ctx, booking_id, "confirmed", expected_version=expected_version, now=timeutil.now())


def cancel(session: Session, ctx: TenantContext, booking_id: str, reason: str | None, expected_version: int | None = None) -> Booking:
    ctx = permissions.require(session, ctx, "bookings.cancel")
    booking = _transition(session, ctx, booking_id, "cancelled", expected_version=expected_version,
                          now=timeutil.now(), reason=reason)
    booking.cancel_reason = reason
    session.commit()
    return booking


def check_in(session: Session, ctx: TenantContext, booking_id: str) -> Booking:
    ctx = permissions.require(session, ctx, "bookings.check_in")
    return _transition(session, ctx, booking_id, "checked_in", expected_version=None, now=timeutil.now())


# Correcting the amount charged and who took part: permission "revenue.record" (Cấu hình > Phân quyền).


def _require_revenue(session: Session, ctx: TenantContext) -> None:
    permissions.require(session, ctx, "revenue.record")


def _check_charged(charged_vnd: int) -> None:
    if not 0 <= charged_vnd <= commissions.MAX_AMOUNT:
        raise InvalidRequest("The amount charged must be zero or more", code="invalid_amount")


def _check_discount(session: Session, ctx: TenantContext, price_vnd: int, charged_vnd: int, before: int | None = None) -> None:
    """The desk charges less than the price list only within the free discount, as on a quote. More is for who approves
    discounts; accountants record what was agreed (Excel nghiệp vụ kế toán KT-003). ``before``: an amount already
    allowed, which may stay or go up."""
    from spa.services import finance  # noqa: PLC0415

    if charged_vnd * 100 >= price_vnd * (100 - finance.FREE_DISCOUNT_PCT) or (before is not None and charged_vnd >= before):
        return
    if ctx.has_role("accountant") or permissions.has(session, ctx, "discounts.approve"):
        return
    raise Forbidden("A larger discount needs the owner or a manager", code="discount_needs_manager",
                    details={"max_pct": finance.FREE_DISCOUNT_PCT})


def _price(service: Service, price_vnd: int | None) -> int:
    """What a visit costs: the price list's, or for a service without a fixed price what the desk entered (0: not yet)."""
    if price_vnd is None:
        return service.price_vnd
    if not service.price_varies:
        raise InvalidRequest("This service has a fixed price", code="price_is_fixed")
    _check_charged(price_vnd)
    return price_vnd


def _check_free(session: Session, ctx: TenantContext) -> None:
    """A service without a fixed price done for nothing: there is no list price to measure the discount against, so it
    is always for who approves discounts."""
    if not permissions.has(session, ctx, "discounts.approve"):
        raise Forbidden("Enter the price; only the owner or a manager gives this for free", code="free_needs_manager")


def set_price(session: Session, ctx: TenantContext, booking_id: str, price_vnd: int) -> Booking:
    """Enter the price of a visit still to be done, for a service without a fixed price: whoever books. Once entered they
    can raise it; lowering it is for who approves discounts (the free discount is given when the visit is done)."""
    ctx = permissions.require(session, ctx, "bookings.add")
    now = timeutil.now()
    booking = _locked_booking(session, ctx, booking_id, now)
    service = session.get(Service, booking.service_id)
    price = _price(service, price_vnd)
    if booking.status not in ACTIVE_STATUSES:
        session.commit()  # keep hold expiries done above
        raise Conflict("The price can be changed until the service is done", code="price_locked")
    before = booking.price_vnd
    if price < before and not permissions.has(session, ctx, "discounts.approve"):
        session.commit()
        raise Forbidden("Only the owner or a manager lowers a price already entered", code="price_lower_needs_manager")
    if price != before:
        booking.price_vnd = price
        booking.version += 1
        booking.updated_at = now
        _event(session, booking, ctx, "priced", previous=before, price_vnd=price)
        from spa.services import audit  # noqa: PLC0415

        audit.note(session, ctx.organization_id, entity_type="booking_price", entity_id=booking.id,
                   label=f"Giá lịch hẹn · {service.name}", branch_id=booking.branch_id,
                   changes={"price_vnd": [before, price]})
    session.commit()
    return booking


_UNSET = object()


def _helper(session: Session, ctx: TenantContext, booking: Booking, employee_id: str | None, role: str) -> str | None:
    """An assistant or a customer-care / collaborator credited on the booking: someone of this spa, not the performer."""
    if employee_id is None:
        return None
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id or not employee.is_active:
        raise NotFound("Employee not found")
    if role == "assistant" and employee_id == booking.employee_id:
        raise InvalidRequest("The assistant is someone other than the person doing the service", code="assistant_is_performer")
    return employee_id


def _set_helpers(session: Session, ctx: TenantContext, booking: Booking, assistant_employee_id, sales_employee_id) -> bool:
    changed = {}
    if assistant_employee_id is not _UNSET:
        value = _helper(session, ctx, booking, assistant_employee_id, "assistant")
        if value != booking.assistant_employee_id:
            changed["assistant_employee_id"] = (booking.assistant_employee_id, value)
            booking.assistant_employee_id = value
    if sales_employee_id is not _UNSET:
        value = _helper(session, ctx, booking, sales_employee_id, "seller")
        if value != booking.sales_employee_id:
            changed["sales_employee_id"] = (booking.sales_employee_id, value)
            booking.sales_employee_id = value
    if changed:
        from spa.models import BookingStaff  # noqa: PLC0415

        # A single name given now replaces a split recorded before for that role.
        roles = [r for r, k in (("assistant", "assistant_employee_id"), ("seller", "sales_employee_id")) if k in changed]
        session.execute(delete(BookingStaff).where(BookingStaff.booking_id == booking.id, BookingStaff.role.in_(roles)))
        _event(session, booking, ctx, "people", **{k: v[1] for k, v in changed.items()},
               previous={k: v[0] for k, v in changed.items()})
        if "assistant_employee_id" in changed:
            sync_team(session, ctx, booking)
    return bool(changed)


def complete(session: Session, ctx: TenantContext, booking_id: str, charged_vnd: int | None = None, *,
             assistant_employee_id=_UNSET, sales_employee_id=_UNSET, plan_item_id: str | None = None) -> Booking:
    """Mark the service done. ``charged_vnd``: what the customer actually paid, if not the list price.
    ``assistant_employee_id`` / ``sales_employee_id``: the assistant and the customer-care / collaborator
    credited for it (commission), when given. ``plan_item_id``: a session of the customer's package (or a
    line of their treatment plan) for this service, used up by this visit: the booking then costs what
    that session is worth, in the same transaction."""
    if plan_item_id is not None and charged_vnd is not None:
        raise InvalidRequest("A package session sets the amount itself", code="charged_with_package")
    ctx = permissions.require(session, ctx, "sessions.complete")
    booking = _get_booking(session, ctx, booking_id)
    records_revenue = permissions.has(session, ctx, "revenue.record")
    if not sees_booking(session, ctx, booking) or (not records_revenue and booking.employee_id != ctx.employee_id):
        raise Forbidden("You can only complete your own bookings", code="not_your_booking")
    if not records_revenue:
        if charged_vnd is not None and charged_vnd != booking.price_vnd:
            # Their commission depends on it: the front desk enters what was paid.
            raise Forbidden("The front desk records the amount charged", code="charged_by_front_desk")
    if charged_vnd is not None:
        _check_charged(charged_vnd)
        _check_discount(session, ctx, booking.price_vnd, charged_vnd)
    unpriced = plan_item_id is None and not booking.price_vnd and session.get(Service, booking.service_id).price_varies
    if unpriced and charged_vnd is None:
        raise Conflict("Enter the price of this visit first", code="price_missing")
    if unpriced and charged_vnd == 0:
        _check_free(session, ctx)
    # The package session is checked before anything changes: the booking is not completed on a refusal.
    plan_line = _plan_item(session, ctx, booking, plan_item_id) if plan_item_id is not None else None
    commissions.ensure_month_open(session, booking)
    if records_revenue:  # check who is credited before anything changes
        for value, role in ((assistant_employee_id, "assistant"), (sales_employee_id, "seller")):
            if value is not _UNSET:
                _helper(session, ctx, booking, value, role)
    extra = {"charged_vnd": charged_vnd} if charged_vnd is not None else {}
    booking = _transition(session, ctx, booking_id, "completed", expected_version=None, now=timeutil.now(), **extra)
    if charged_vnd is not None:
        booking.charged_vnd = charged_vnd
        if unpriced:  # entered only now: later discounts are measured against it
            booking.price_vnd = charged_vnd
    if records_revenue:  # who else earns on it is the front desk's to record
        _set_helpers(session, ctx, booking, assistant_employee_id, sales_employee_id)
    # Materials of the service's standard usage leave stock (phase 2).
    from spa.services import inventory

    inventory.consume_for_service(session, organization_id=booking.organization_id, branch_id=booking.branch_id,
                                  service_id=booking.service_id, factor=1, user_id=ctx.user_id,
                                  booking_id=booking.id, customer_id=booking.customer_id)
    from spa.services import customers as customer_records

    customer_records.mark_status_from_booking(session, booking.customer_id, "customer")
    if plan_line is not None:
        from spa.services import finance

        finance.mark_done(session, ctx, *plan_line, booking_id=booking.id)
    session.commit()
    return booking


def _plan_item(session: Session, ctx: TenantContext, booking: Booking, plan_item_id: str):
    """(line, plan) of the customer's package or plan that this visit uses, refused if it cannot be."""
    from spa.models import TreatmentPlan, TreatmentPlanItem
    from spa.services import finance

    item = session.get(TreatmentPlanItem, plan_item_id)
    plan = session.get(TreatmentPlan, item.plan_id) if item is not None else None
    if plan is None or plan.organization_id != ctx.organization_id or plan.customer_id != booking.customer_id:
        raise NotFound("Package session not found", code="plan_item_not_found")
    if item.service_id != booking.service_id:
        raise Conflict("That session is for another service", code="plan_item_other_service")
    if item.booking_id is not None:
        raise Conflict("That session is already used", code="plan_item_locked")
    finance.check_usable(session, item, plan)
    return item, plan


def set_charged(session: Session, ctx: TenantContext, booking_id: str, charged_vnd: int) -> Booking:
    """Correct what a completed booking's customer paid (commission follows while the month is open)."""
    _require_revenue(session, ctx)
    _check_charged(charged_vnd)
    booking = _get_booking(session, ctx, booking_id)
    if booking.status != "completed":
        raise Conflict("Only a completed booking has an amount charged", code="not_completed")
    from spa.models import TreatmentPlanItem  # noqa: PLC0415

    if session.execute(select(TreatmentPlanItem.id).where(TreatmentPlanItem.booking_id == booking.id)).first():
        raise Conflict("Buổi này tính tiền theo kế hoạch điều trị / gói: sửa ở dòng kế hoạch, không sửa ở lịch hẹn",
                       code="charged_by_plan_line")
    commissions.ensure_month_open(session, booking)
    before = booking.charged_vnd if booking.charged_vnd is not None else booking.price_vnd
    if before != charged_vnd:
        _check_discount(session, ctx, booking.price_vnd or before, charged_vnd, before)
        booking.charged_vnd = charged_vnd
        booking.version += 1
        booking.updated_at = timeutil.now()
        _event(session, booking, ctx, "charged", previous=before, charged_vnd=charged_vnd)
        from spa.services import audit  # noqa: PLC0415

        audit.note(session, ctx.organization_id, entity_type="booking_charged", entity_id=booking.id,
                   label=f"Doanh thu lịch {booking.start_at:%d/%m/%Y %H:%M}", branch_id=booking.branch_id,
                   changes={"charged_vnd": [before, charged_vnd]})
    session.commit()
    return booking


def set_people(session: Session, ctx: TenantContext, booking_id: str, *, assistant_employee_id=_UNSET,
               sales_employee_id=_UNSET) -> Booking:
    """Record or correct the assistant and the customer-care / collaborator of a booking (commission follows
    while its month is open)."""
    _require_revenue(session, ctx)
    booking = _get_booking(session, ctx, booking_id)
    if booking.status in ("cancelled", "expired"):
        raise Conflict("Booking is cancelled", code="booking_cancelled")
    commissions.ensure_month_open(session, booking)
    if _set_helpers(session, ctx, booking, assistant_employee_id, sales_employee_id):
        booking.version += 1
        booking.updated_at = timeutil.now()
    session.commit()
    return booking


def record_service(session: Session, ctx: TenantContext, *, branch_id: str, customer_id: str,
                   employee_id: str, service_id: str | None = None, done_at: datetime | None = None,
                   discount_vnd: int = 0, plan_item_id: str | None = None, note: str | None = None,
                   idempotency_key: str | None = None, staff: list[dict] | None = None,
                   price_vnd: int | None = None) -> Booking:
    """Record a service already done, as a completed visit (Excel nghiệp vụ kế toán KT-003: the accountant
    records the service, its price and discount): permission "revenue.record". Nothing is scheduled, so no room
    or shift is checked; the time is now or earlier, in an open period. ``plan_item_id``: the line of the
    customer's plan or quote that was done (its price and discount apply). ``staff``: the people who took part
    (tư vấn, thực hiện, giới thiệu, phụ tá, CTV), saved with the visit; they can be changed later
    (PUT /bookings/{id}/staff) and earn their commission like any other visit."""
    _require_revenue(session, ctx)
    return record_done(session, ctx, branch_id=branch_id, customer_id=customer_id, employee_id=employee_id,
                       service_id=service_id, done_at=done_at, discount_vnd=discount_vnd, plan_item_id=plan_item_id,
                       note=note, idempotency_key=idempotency_key, staff=staff, price_vnd=price_vnd)


def record_done(session: Session, ctx: TenantContext, *, branch_id: str, customer_id: str, employee_id: str,
                service_id: str | None = None, done_at: datetime | None = None, discount_vnd: int = 0,
                plan_item_id: str | None = None, note: str | None = None, idempotency_key: str | None = None,
                staff: list[dict] | None = None,
                price_vnd: int | None = None) -> Booking:
    """The body of ``record_service``. The caller has checked who may record this service."""
    from spa.models import TreatmentPlan, TreatmentPlanItem  # noqa: PLC0415
    from spa.services import finance, inventory, periods  # noqa: PLC0415
    from spa.services import customers as customer_records  # noqa: PLC0415

    plan_line = None
    if plan_item_id is not None:
        item = session.get(TreatmentPlanItem, plan_item_id)
        plan = session.get(TreatmentPlan, item.plan_id) if item is not None else None
        if plan is None or plan.organization_id != ctx.organization_id or plan.customer_id != customer_id:
            raise NotFound("Plan line not found", code="plan_item_not_found")
        if service_id is not None and service_id != item.service_id:
            raise Conflict("That line is for another service", code="plan_item_other_service")
        if discount_vnd:
            raise InvalidRequest("The plan line has its own price and discount", code="discount_with_plan_item")
        finance.check_usable(session, item, plan)
        service_id = item.service_id
        branch_id = plan.branch_id
        plan_line = (item, plan)
    if service_id is None:
        raise InvalidRequest("Choose the service", code="service_required")
    branch, service, customer = _load_refs(session, ctx, branch_id, service_id, customer_id)
    employee = session.get(Employee, employee_id)
    if (employee is None or employee.organization_id != ctx.organization_id or not employee.is_active
            or employee.department == "collaborator"):
        raise NotFound("Employee not found", code="employee_not_found")
    now = timeutil.now()
    done_at = timeutil.require_aware(done_at, "done_at") if done_at is not None else now
    if done_at > now + timedelta(minutes=5):
        raise InvalidRequest("A service is recorded once it is done: the time cannot be later than now",
                             code="done_in_future")
    price = _price(service, price_vnd) if plan_line is None else service.price_vnd
    if plan_line is None and service.price_varies and not price:
        if price_vnd is None:
            raise Conflict("Enter the price of this visit first", code="price_missing")
        _check_free(session, ctx)
    if not 0 <= discount_vnd <= price:
        raise InvalidRequest("The discount is between 0 and the price", code="invalid_discount")
    _check_discount(session, ctx, price, price - discount_vnd)
    periods.ensure_open(session, ctx.organization_id, done_at, branch.timezone, "recorded service")
    note = (note or "").strip()[:2000] or None
    staff = [dict(s) for s in staff or []]
    performers = [s.get("employee_id") for s in staff if s.get("role") == "performer"]
    if performers and employee.id not in performers:
        raise InvalidRequest("The person who did the service is one of the performers listed",
                             code="performer_not_listed")
    key = idempotency_key or f"record:{new_id()}"
    fingerprint = _fingerprint(kind="record", branch_id=branch.id, customer_id=customer.id, service_id=service.id,
                               employee_id=employee.id, done_at=done_at.isoformat(), discount_vnd=discount_vnd,
                               plan_item_id=plan_item_id, staff=staff,
                               **({"price_vnd": price_vnd} if price_vnd is not None else {}))
    replay = _replay(session, ctx, key, fingerprint)
    if replay is not None:
        return replay
    end = done_at + timedelta(minutes=service.duration_minutes)
    booking = Booking(organization_id=ctx.organization_id, branch_id=branch.id, customer_id=customer.id,
                      service_id=service.id, employee_id=employee.id, start_at=done_at, end_at=end, block_end_at=end,
                      status="completed", channel="walk_in", price_vnd=price,
                      charged_vnd=price - discount_vnd if discount_vnd else None,
                      idempotency_key=key, request_fingerprint=fingerprint, note=note, created_by_user_id=ctx.user_id,
                      accepted_at=now, created_at=now, updated_at=now)
    session.add(booking)
    session.flush()
    commissions.ensure_month_open(session, booking)
    _event(session, booking, ctx, "completed", previous=None, recorded=True, discount_vnd=discount_vnd)
    inventory.consume_for_service(session, organization_id=booking.organization_id, branch_id=booking.branch_id,
                                  service_id=booking.service_id, factor=1, user_id=ctx.user_id,
                                  booking_id=booking.id, customer_id=booking.customer_id)
    customer_records.mark_status_from_booking(session, booking.customer_id, "customer")
    if plan_line is not None:
        finance.mark_done(session, ctx, *plan_line, booking_id=booking.id)
    if staff:
        commissions.apply_staff(session, ctx, booking, staff)
    from spa.services import audit  # noqa: PLC0415

    charged = booking.charged_vnd if booking.charged_vnd is not None else booking.price_vnd
    audit.note(session, ctx.organization_id, entity_type="booking_recorded", entity_id=booking.id,
               label=f"Ghi nhận dịch vụ {service.name} · {customer.full_name} · "
                     f"{done_at.astimezone(timeutil.zone(branch.timezone)):%d/%m/%Y %H:%M}",
               branch_id=booking.branch_id,
               changes={"price_vnd": [None, booking.price_vnd], "charged_vnd": [None, charged],
                        "employee_id": [None, employee.id]})
    session.commit()
    return booking


def mark_no_show(session: Session, ctx: TenantContext, booking_id: str) -> Booking:
    ctx = permissions.require(session, ctx, "bookings.check_in")
    now = timeutil.now()
    booking = _get_booking(session, ctx, booking_id)
    if booking.start_at > now:
        raise Conflict("Cannot mark no-show before the booking starts", code="not_started")
    return _transition(session, ctx, booking_id, "no_show", expected_version=None, now=now)


def reschedule(
    session: Session,
    ctx: TenantContext,
    booking_id: str,
    *,
    expected_version: int,
    start_at: datetime,
    employee_id: str | None = None,
    branch_id: str | None = None,
    reason: str | None = None,
    why: str | None = None,
) -> Booking:
    """Move a booking to another time, person or branch (TC-002-22). The new place is checked like a new
    booking (shift, skill, room / machine, the customer's other bookings, the service offered there).
    ``reason``: typed by staff; ``why``: a system cause (e.g. "assigned" by a category lead) that also tells
    the notifications. Both are kept in the history."""
    ctx = permissions.require(session, ctx, "bookings.assign" if why == "assigned" else "bookings.edit")
    now = timeutil.now()
    start_at = _check_start(start_at, now)
    booking = _locked_booking(session, ctx, booking_id, now)
    target_branch_id = branch_id or booking.branch_id
    try:
        _check_version(booking, expected_version)
        if booking.status not in ("held", "confirmed"):
            raise Conflict(f"Cannot reschedule a {booking.status} booking", code="invalid_transition")
        service = session.get(Service, booking.service_id)
        if target_branch_id != booking.branch_id:
            target = load_branch(session, ctx, target_branch_id)
            business_models.check_service_at_branch(target, service)
            _lock_branch(session, target_branch_id)
            _expire_holds(session, target_branch_id, now)
        qualified = _qualified_employees(session, ctx.organization_id, target_branch_id, booking.service_id)
        if employee_id is not None and employee_id not in {e.id for e in qualified}:
            raise InvalidRequest("This employee is not qualified for the service", code="employee_not_qualified")
        end_at = start_at + timedelta(minutes=service.duration_minutes)
        team_ids = [e for e in booking_team.ids_of(session, booking) if e != employee_id]
        planner = _Planner(session, ctx.organization_id, target_branch_id, service, qualified, start_at, end_at, now,
                           booking.customer_id, exclude_booking_id=booking.id, helper_ids=team_ids)
        choice, refusal = planner.plan(start_at, employee_id)
        if choice is None and why == "assigned":  # same time, another person: as the front desk may book it
            choice, refusal = _Planner(session, ctx.organization_id, target_branch_id, service, qualified, start_at, end_at,
                                       now, booking.customer_id, exclude_booking_id=booking.id,
                                       back_to_back=True, helper_ids=team_ids).plan(start_at, employee_id)
        if choice is None:
            taken = planner.busy_helpers(start_at, end_at) if refusal == "helper_busy" else []
            if taken:
                raise _helper_conflict(session, taken)
            raise Conflict(_REASON_MESSAGES[refusal], code=refusal)
    except (Conflict, InvalidRequest, NotFound):
        session.commit()  # keep hold expiries done above
        raise
    old = {"start_at": booking.start_at.isoformat(), "employee_id": booking.employee_id, "branch_id": booking.branch_id}
    _release(session, booking.id)
    booking.branch_id = target_branch_id
    booking.start_at = start_at
    booking.end_at = end_at
    booking.block_end_at = end_at + timedelta(minutes=service.buffer_minutes)
    booking.employee_id = choice.employee.id
    booking_team.change_lead(session, booking, old["employee_id"], choice.employee.id)
    if booking.status == "held":
        booking.hold_expires_at = now + timedelta(minutes=settings.BOOKING_HOLD_MINUTES)
    booking.version += 1
    booking.updated_at = now
    session.flush()
    _reserve(session, booking, choice, booking_team.ids_of(session, booking))
    new = {"start_at": start_at.isoformat(), "employee_id": choice.employee.id, "branch_id": target_branch_id}
    _event(session, booking, ctx, "moved_branch" if old["branch_id"] != target_branch_id else "rescheduled",
           old=old, new=new, reason=(reason or "").strip()[:500] or why or None)
    session.commit()
    return booking


def record_event(session: Session, booking: Booking, ctx: TenantContext | None, event_type: str, **details) -> None:
    """Append to a booking's history (and tell the people concerned) from another service."""
    _event(session, booking, ctx, event_type, **details)


def free_performers(session: Session, booking: Booking, service: Service) -> list[Employee]:
    """Everyone qualified who could take ``booking`` at its current time instead (on shift, free,
    rooms/machines as when booking), the current performer included."""
    qualified = _qualified_employees(session, booking.organization_id, booking.branch_id, booking.service_id)
    planner = _Planner(session, booking.organization_id, booking.branch_id, service, qualified, booking.start_at,
                       booking.end_at, timeutil.now(), booking.customer_id, exclude_booking_id=booking.id, back_to_back=True,
                       helper_ids=booking_team.ids_of(session, booking))
    return [e for e in qualified if planner.plan(booking.start_at, e.id)[0] is not None]


# --------------------------------------------------------------------------- queries


EVENT_LABELS = {"created": "Đặt lịch", "confirmed": "Xác nhận", "cancelled": "Hủy lịch", "checked_in": "Khách đến",
                "completed": "Hoàn thành", "no_show": "Không đến", "hold_expired": "Hết giữ chỗ",
                "rescheduled": "Đổi giờ / người làm", "moved_branch": "Chuyển chi nhánh", "charged": "Sửa thành tiền",
                "priced": "Nhập giá"}


def history(session: Session, ctx: TenantContext, booking_id: str) -> list[dict]:
    """What happened to a booking, oldest first, in words (who, when, from where to where)."""
    booking = get_booking(session, ctx, booking_id)
    rows = list(session.execute(select(BookingEvent).where(BookingEvent.booking_id == booking.id)
                                .order_by(BookingEvent.created_at, BookingEvent.id)).scalars())
    details = [json.loads(r.details_json or "{}") for r in rows]
    emp_ids, branch_ids = set(), set()
    for d in details:
        for side in (d.get("old") or {}, d.get("new") or {}):
            emp_ids.add(side.get("employee_id"))
            branch_ids.add(side.get("branch_id"))
    emps = dict(session.execute(select(Employee.id, Employee.full_name).where(Employee.id.in_(emp_ids - {None})))
                .all()) if emp_ids - {None} else {}
    branches = dict(session.execute(select(Branch.id, Branch.name).where(Branch.id.in_(branch_ids - {None})))
                    .all()) if branch_ids - {None} else {}
    users = dict(session.execute(select(User.id, User.full_name).where(
        User.id.in_({r.actor_user_id for r in rows if r.actor_user_id}))).all()) if rows else {}

    def side(d):
        if not d:
            return None
        return {"start_at": d.get("start_at"), "employee": emps.get(d.get("employee_id")),
                "branch": branches.get(d.get("branch_id"))}

    return [{"type": r.event_type, "label": EVENT_LABELS.get(r.event_type, r.event_type), "at": r.created_at,
             "by": users.get(r.actor_user_id), "old": side(d.get("old")), "new": side(d.get("new")),
             "reason": d.get("reason"), "charged_vnd": d.get("charged_vnd"), "price_vnd": d.get("price_vnd")} for r, d in zip(rows, details, strict=True)]


def get_booking(session: Session, ctx: TenantContext, booking_id: str) -> Booking:
    ctx = permissions.require(session, ctx, "bookings.view")
    booking = _get_booking(session, ctx, booking_id)
    if not sees_booking(session, ctx, booking):
        raise Forbidden("You can only view your own bookings", code="not_your_booking")
    return booking


def sees_booking(session: Session, ctx: TenantContext, booking: Booking) -> bool:
    """Whether the account's data scope for bookings covers this one."""
    return session.execute(select(Booking.id).where(Booking.id == booking.id, own_bookings(session, ctx))).first() is not None


def own_bookings(session: Session, ctx: TenantContext):
    """SQL condition: the visits the account's data scope covers, as performer or assistant; "assigned": also those
    of its own customers and those it booked."""
    from spa.services import customers as customer_records  # noqa: PLC0415

    reach = permissions.people(session, ctx, "bookings")
    if reach.everyone:
        return reach.where(Booking.employee_id, Booking.branch_id)
    if reach.kind == "assigned":
        return and_(ctx.only(Booking.branch_id), or_(
            reach.where(Booking.employee_id), booking_team.helping(reach.where), Booking.created_by_user_id == ctx.user_id,
            Booking.customer_id.in_(select(Customer.id).where(customer_records.visible_condition(session, ctx)))))
    return or_(reach.where(Booking.employee_id), booking_team.helping(reach.where))


def list_bookings(
    session: Session,
    ctx: TenantContext,
    *,
    branch_id: str,
    start_day: date,
    end_day: date,
    employee_id: str | None = None,
    customer_id: str | None = None,
    status: str | None = None,
) -> list[Booking]:
    ctx = permissions.require(session, ctx, "bookings.view")
    branch = load_branch(session, ctx, branch_id)
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
    query = select(Booking).where(
        Booking.organization_id == ctx.organization_id,
        Booking.branch_id == branch_id,
        Booking.start_at >= start,
        Booking.start_at < end,
        own_bookings(session, ctx),
    )
    if employee_id:
        query = query.where(Booking.employee_id == employee_id)
    if customer_id:
        query = query.where(Booking.customer_id == customer_id)
    if status:
        query = query.where(Booking.status == status)
    return list(session.execute(query.order_by(Booking.start_at)).scalars())
