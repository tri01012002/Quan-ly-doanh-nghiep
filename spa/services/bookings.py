"""Booking engine: availability search, holds, confirmation, reschedule and status flow.

Adapted from the interview project's scheduling service:

* every write takes the branch ``ScheduleLock`` row first, so conflict checks
  and inserts for one branch are serialized (PostgreSQL row lock / SQLite write lock);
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

from sqlalchemy import and_, delete, not_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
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
from spa.services import commissions
from spa.services import business_models
from spa.services.catalog import required_resource_types
from spa.tenancy import EVERYONE, FRONT_DESK, TenantContext, load_branch

TRANSITIONS: dict[str, set[str]] = {
    "held": {"confirmed", "cancelled", "expired"},
    "confirmed": {"checked_in", "cancelled", "no_show"},
    "checked_in": {"completed"},
    "completed": set(),
    "cancelled": set(),
    "no_show": set(),
    "expired": set(),
}
RELEASING_STATUSES = {"cancelled", "completed", "no_show", "expired"}
PERFORMER_ROLES = ("technician", "doctor")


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
) -> dict[str, list[tuple[datetime, datetime]]]:
    if not keys:
        return {}
    query = (
        select(BookingReservation.key, BookingReservation.start_at, BookingReservation.end_at)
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
                Employee.branch_id == branch_id,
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
    """Snapshot of shifts and reservations for one service over a time window."""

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
        employee_ids = [e.id for e in self.employees]
        self.shifts = defaultdict(list)
        if employee_ids:
            for employee_id, s, e in self.session.execute(
                select(Shift.employee_id, Shift.start_at, Shift.end_at).where(
                    Shift.employee_id.in_(employee_ids),
                    Shift.status == "planned",
                    Shift.start_at < span_end,
                    Shift.end_at > self.window_start,
                )
            ):
                self.shifts[employee_id].append((s, e))
        args = (self.window_start, span_end, self.now, self.exclude_booking_id)
        self.employee_busy = _busy(self.session, self.organization_id, "employee", employee_ids, *args)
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
        self.resource_busy = _busy(self.session, self.organization_id, "resource", resource_ids, *args)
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

    def plan(self, start: datetime, employee_id: str | None = None) -> tuple[_Choice | None, str]:
        """Best assignment for a booking starting at ``start``, or (None, reason)."""
        end = start + self.duration
        block_end = end + self.buffer
        if not _free(self.customer_busy, start, end):
            return None, "customer_busy"
        resources: dict[str, str] = {}
        for resource_type in self.required_types:
            free = [r for r in self.resources_by_type.get(resource_type, []) if _free(self.resource_busy.get(r.id, []), start, block_end)]
            if not free:
                return None, "resource_unavailable"
            resources[resource_type] = free[0].id
        candidates = [e for e in self.employees if employee_id is None or e.id == employee_id]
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
    changed = session.execute(
        update(ScheduleLock).where(ScheduleLock.branch_id == branch_id).values(generation=ScheduleLock.generation + 1)
    )
    if changed.rowcount != 1:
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


def _reserve(session: Session, booking: Booking, choice: _Choice) -> None:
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
    session.add_all(rows)


def _check_start(start: datetime, now: datetime) -> datetime:
    start = timeutil.require_aware(start, "start_at")
    if start < now + timedelta(minutes=settings.BOOKING_MIN_LEAD_MINUTES):
        raise InvalidRequest("Start time is in the past or too soon", code="start_too_soon")
    if start > now + timedelta(days=settings.BOOKING_MAX_HORIZON_DAYS):
        raise InvalidRequest("Start time is too far in the future", code="start_too_far")
    return start


_REASON_MESSAGES = {
    "customer_busy": "The customer already has another booking at this time",
    "resource_unavailable": "No free room/equipment for this service at this time",
    "employee_not_on_shift": "No qualified employee is on shift at this time",
    "employee_busy": "The employee is busy at this time",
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
    ctx.require(*EVERYONE)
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
) -> tuple[Booking, bool]:
    """Create a booking (confirmed, or a short ``held`` reservation). Returns (booking, created)."""
    ctx.require(*FRONT_DESK)
    if channel not in BOOKING_CHANNELS:
        raise InvalidRequest(f"channel must be one of {BOOKING_CHANNELS}")
    start_at = timeutil.require_aware(start_at, "start_at")
    if sales_employee_id is None and ctx.role == "telesale":
        sales_employee_id = ctx.employee_id
    fingerprint = _fingerprint(
        branch_id=branch_id, customer_id=customer_id, service_id=service_id, start_at=start_at.isoformat(),
        employee_id=employee_id, hold=hold, channel=channel, sales_employee_id=sales_employee_id,
    )
    replay = _replay(session, ctx, idempotency_key, fingerprint)
    if replay is not None:
        return replay, False

    _, service, customer = _load_refs(session, ctx, branch_id, service_id, customer_id)
    if sales_employee_id is not None:
        seller = session.get(Employee, sales_employee_id)
        if seller is None or seller.organization_id != ctx.organization_id:
            raise NotFound("Sales employee not found")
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
    planner = _Planner(session, ctx.organization_id, branch_id, service, qualified, start_at, end_at, now, customer.id)
    choice, reason = planner.plan(start_at, employee_id)
    if choice is None:
        session.rollback()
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
        price_vnd=service.price_vnd,
        idempotency_key=idempotency_key,
        request_fingerprint=fingerprint,
        note=note,
        created_by_user_id=ctx.user_id,
        conversation_id=conversation_id,
        created_at=now,
        updated_at=now,
    )
    session.add(booking)
    try:
        session.flush()
        _reserve(session, booking, choice)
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
    ctx.require(*FRONT_DESK)
    return _transition(session, ctx, booking_id, "confirmed", expected_version=expected_version, now=timeutil.now())


def cancel(session: Session, ctx: TenantContext, booking_id: str, reason: str | None, expected_version: int | None = None) -> Booking:
    ctx.require(*FRONT_DESK)
    booking = _transition(session, ctx, booking_id, "cancelled", expected_version=expected_version,
                          now=timeutil.now(), reason=reason)
    booking.cancel_reason = reason
    session.commit()
    return booking


def check_in(session: Session, ctx: TenantContext, booking_id: str) -> Booking:
    ctx.require("owner", "manager", "receptionist")
    return _transition(session, ctx, booking_id, "checked_in", expected_version=None, now=timeutil.now())


CHARGERS = ("owner", "manager", "receptionist", "accountant")


def _check_charged(charged_vnd: int) -> None:
    if not 0 <= charged_vnd <= commissions.MAX_AMOUNT:
        raise InvalidRequest("The amount charged must be zero or more", code="invalid_amount")


def complete(session: Session, ctx: TenantContext, booking_id: str, charged_vnd: int | None = None) -> Booking:
    """Mark the service done. ``charged_vnd``: what the customer actually paid, if not the list price."""
    ctx.require("owner", "manager", "receptionist", *PERFORMER_ROLES)
    booking = _get_booking(session, ctx, booking_id)
    if ctx.role in PERFORMER_ROLES:
        if booking.employee_id != ctx.employee_id:
            raise Forbidden("You can only complete your own bookings", code="not_your_booking")
        if charged_vnd is not None and charged_vnd != booking.price_vnd:
            # Their commission depends on it: the front desk enters what was paid.
            raise Forbidden("The front desk records the amount charged", code="charged_by_front_desk")
    if charged_vnd is not None:
        _check_charged(charged_vnd)
    commissions.ensure_month_open(session, booking)
    extra = {"charged_vnd": charged_vnd} if charged_vnd is not None else {}
    booking = _transition(session, ctx, booking_id, "completed", expected_version=None, now=timeutil.now(), **extra)
    if charged_vnd is not None:
        booking.charged_vnd = charged_vnd
    # Materials of the service's standard usage leave stock (phase 2).
    from spa.services import inventory

    inventory.consume_for_service(session, organization_id=booking.organization_id, branch_id=booking.branch_id,
                                  service_id=booking.service_id, factor=1, user_id=ctx.user_id,
                                  booking_id=booking.id, customer_id=booking.customer_id)
    from spa.services import customers as customer_records

    customer_records.mark_status_from_booking(session, booking.customer_id, "customer")
    session.commit()
    return booking


def set_charged(session: Session, ctx: TenantContext, booking_id: str, charged_vnd: int) -> Booking:
    """Correct what a completed booking's customer paid (commission follows while the month is open)."""
    ctx.require(*CHARGERS)
    _check_charged(charged_vnd)
    booking = _get_booking(session, ctx, booking_id)
    if booking.status != "completed":
        raise Conflict("Only a completed booking has an amount charged", code="not_completed")
    commissions.ensure_month_open(session, booking)
    before = booking.charged_vnd if booking.charged_vnd is not None else booking.price_vnd
    if before != charged_vnd:
        booking.charged_vnd = charged_vnd
        booking.version += 1
        booking.updated_at = timeutil.now()
        _event(session, booking, ctx, "charged", previous=before, charged_vnd=charged_vnd)
    session.commit()
    return booking


def mark_no_show(session: Session, ctx: TenantContext, booking_id: str) -> Booking:
    ctx.require("owner", "manager", "receptionist")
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
) -> Booking:
    """Move a booking to another time, person or branch (TC-002-22). The new place is checked like a new
    booking (shift, skill, room / machine, the customer's other bookings, the service offered there)."""
    ctx.require(*FRONT_DESK)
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
        planner = _Planner(session, ctx.organization_id, target_branch_id, service, qualified, start_at, end_at, now,
                           booking.customer_id, exclude_booking_id=booking.id)
        choice, refusal = planner.plan(start_at, employee_id)
        if choice is None:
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
    if booking.status == "held":
        booking.hold_expires_at = now + timedelta(minutes=settings.BOOKING_HOLD_MINUTES)
    booking.version += 1
    booking.updated_at = now
    session.flush()
    _reserve(session, booking, choice)
    new = {"start_at": start_at.isoformat(), "employee_id": choice.employee.id, "branch_id": target_branch_id}
    _event(session, booking, ctx, "moved_branch" if old["branch_id"] != target_branch_id else "rescheduled",
           old=old, new=new, reason=(reason or "").strip()[:500] or None)
    session.commit()
    return booking


# --------------------------------------------------------------------------- queries


EVENT_LABELS = {"created": "Đặt lịch", "confirmed": "Xác nhận", "cancelled": "Hủy lịch", "checked_in": "Khách đến",
                "completed": "Hoàn thành", "no_show": "Không đến", "hold_expired": "Hết giữ chỗ",
                "rescheduled": "Đổi giờ / người làm", "moved_branch": "Chuyển chi nhánh", "charged": "Sửa thành tiền"}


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
             "reason": d.get("reason"), "charged_vnd": d.get("charged_vnd")} for r, d in zip(rows, details, strict=True)]


def get_booking(session: Session, ctx: TenantContext, booking_id: str) -> Booking:
    ctx.require(*EVERYONE)
    booking = _get_booking(session, ctx, booking_id)
    if ctx.role in PERFORMER_ROLES and booking.employee_id != ctx.employee_id:
        raise Forbidden("You can only view your own bookings", code="not_your_booking")
    return booking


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
    ctx.require(*EVERYONE)
    branch = load_branch(session, ctx, branch_id)
    if ctx.role in PERFORMER_ROLES:
        if ctx.employee_id is None:
            return []
        employee_id = ctx.employee_id
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
    query = select(Booking).where(
        Booking.organization_id == ctx.organization_id,
        Booking.branch_id == branch_id,
        Booking.start_at >= start,
        Booking.start_at < end,
    )
    if employee_id:
        query = query.where(Booking.employee_id == employee_id)
    if customer_id:
        query = query.where(Booking.customer_id == customer_id)
    if status:
        query = query.where(Booking.status == status)
    return list(session.execute(query.order_by(Booking.start_at)).scalars())
