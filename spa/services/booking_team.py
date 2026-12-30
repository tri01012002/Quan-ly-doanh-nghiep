"""Who else works on a visit besides its main person: a second doctor or technician (role "performer"), assistants.

Kept as BookingStaff rows, which commissions already read. Their time is taken like the main person's: see
``bookings._reserve`` and ``bookings.sync_team``.
"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from spa.errors import InvalidRequest, NotFound
from spa.models import Booking, BookingStaff, Employee

ROLES = ("performer", "assistant")
MAX_HELPERS = 8


def helping(matches):
    """SQL condition: visits somebody helps with. ``matches`` turns an employee column into a condition."""
    return or_(matches(Booking.assistant_employee_id), Booking.id.in_(
        select(BookingStaff.booking_id).where(BookingStaff.role.in_(ROLES), matches(BookingStaff.employee_id))))


def working(employee_ids):
    """SQL condition: visits one of these people does or helps with."""
    ids = sorted(employee_ids)
    return or_(Booking.employee_id.in_(ids), helping(lambda column: column.in_(ids)))


def of(session: Session, bookings: list[Booking]) -> dict[str, list[tuple[str, str]]]:
    """booking id -> [(employee id, role)] of the helpers; the main person is not in it."""
    out: dict[str, dict[str, str]] = defaultdict(dict)
    by_id = {b.id: b for b in bookings}
    ids = list(by_id)
    for n in range(0, len(ids), 500):
        for row in session.execute(select(BookingStaff).where(
                BookingStaff.booking_id.in_(ids[n:n + 500]), BookingStaff.role.in_(ROLES))
                .order_by(BookingStaff.role.desc(), BookingStaff.created_at, BookingStaff.id)).scalars():
            if row.employee_id != by_id[row.booking_id].employee_id:
                out[row.booking_id].setdefault(row.employee_id, row.role)
    for b in bookings:
        if b.assistant_employee_id and b.assistant_employee_id != b.employee_id:
            out[b.id].setdefault(b.assistant_employee_id, "assistant")
    # Second doctors, then the assistant named on the booking itself, then the others.
    return {b.id: sorted(out[b.id].items(), key=lambda p: (p[1] != "performer", p[0] != b.assistant_employee_id))
            for b in bookings}


def ids_of(session: Session, booking: Booking) -> list[str]:
    return [e for e, _ in of(session, [booking])[booking.id]]


def check(session: Session, organization_id: str, lead_id: str | None, helpers: list[dict]) -> list[tuple[str, str]]:
    """The helpers asked for in a new booking, as (employee id, role)."""
    if not helpers:
        return []
    if lead_id is None:
        raise InvalidRequest("Choose the main person before the others", code="lead_required")
    if len(helpers) > MAX_HELPERS:
        raise InvalidRequest("Too many people on one visit", code="too_many_helpers")
    seen, out = {lead_id}, []
    for item in helpers:
        employee = session.get(Employee, item["employee_id"])
        if employee is None or employee.organization_id != organization_id or not employee.is_active \
                or employee.department == "collaborator":
            raise NotFound("Employee not found", code="employee_not_found")
        if item["role"] not in ROLES:
            raise InvalidRequest("Unknown role", code="invalid_commission_role")
        if employee.id in seen:
            raise InvalidRequest("The same person is twice on this visit", code="helper_twice",
                                 details={"employee": employee.full_name})
        seen.add(employee.id)
        out.append((employee.id, item["role"]))
    return out


def write(session: Session, booking: Booking, helpers: list[tuple[str, str]]) -> None:
    """Put the helpers on a new booking. People in one role share its commission equally until somebody says otherwise."""
    from spa.services.commissions import normalize_shares  # noqa: PLC0415

    doing = [booking.employee_id, *(e for e, role in helpers if role == "performer")]
    assisting = [e for e, role in helpers if role == "assistant"]
    # Alone in the role: the booking's own field says it, as for every other booking.
    for role, people in (("performer", doing if len(doing) > 1 else []), ("assistant", assisting if len(assisting) > 1 else [])):
        for employee_id, share in zip(people, normalize_shares([1] * len(people)) if people else [], strict=True):
            session.add(BookingStaff(organization_id=booking.organization_id, booking_id=booking.id,
                                     employee_id=employee_id, role=role, share_bp=share))
    if assisting:
        booking.assistant_employee_id = assisting[0]
    session.flush()


def change_lead(session: Session, booking: Booking, old: str, new: str) -> None:
    """The main person changed: the part recorded for the old one goes to the new one, who no longer assists."""
    if old == new:
        return
    rows = session.execute(select(BookingStaff).where(BookingStaff.booking_id == booking.id, BookingStaff.role.in_(ROLES))
                           .order_by(BookingStaff.created_at, BookingStaff.id)).scalars().all()
    doing = {r.employee_id: r for r in rows if r.role == "performer"}
    if old in doing and new in doing:
        share = doing[old].share_bp
        session.delete(doing[old])
        session.flush()
        doing[new].share_bp += share
    elif old in doing:
        doing[old].employee_id = new
    assisting = [r for r in rows if r.role == "assistant"]
    left = [r for r in assisting if r.employee_id != new]
    for r in assisting:
        if r.employee_id == new:
            if left:
                left[0].share_bp += r.share_bp
            session.delete(r)
    if booking.assistant_employee_id == new:
        booking.assistant_employee_id = left[0].employee_id if left else None
    session.flush()
