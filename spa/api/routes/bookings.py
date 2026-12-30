"""Availability search and bookings."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from spa.api.deps import ContextDep, SessionDep
from spa.models import Booking
from spa.schemas.api import BookingIn, BookingOut, BookingPeopleIn, BookingStaffIn, CancelIn, ChargedIn, CompleteIn, PriceIn, RecordServiceIn, RescheduleIn, SlotOut, VersionIn
from spa.services import auto_invoices, bookings, commissions
from spa.services import customers as customer_records

router = APIRouter(tags=["bookings"])


def _out(booking: Booking) -> BookingOut:
    out = BookingOut.model_validate(booking)
    out.status = bookings.effective_status(booking)
    return out


def _shown(session, ctx, rows: list[Booking]) -> list[BookingOut]:
    """Bookings to read: of a colleague's customer the hour, not what was written about them."""
    names = customer_records.names(session, ctx, [b.customer_id for b in rows], at_the_desk=True)
    out = []
    for b in rows:
        row = _out(b)
        if names.get(b.customer_id) == customer_records.HIDDEN_NAME:
            row.note = row.cancel_reason = None
        out.append(row)
    return out


@router.get("/availability", response_model=list[SlotOut])
def availability(branch_id: str, service_id: str, day: date, session: SessionDep, ctx: ContextDep,
                 employee_id: str | None = None, customer_id: str | None = None,
                 exclude_booking_id: str | None = None):
    """Free start times for a service on a day, with the employees who can take each one.

    ``exclude_booking_id``: ignore that booking's own time, to find where it could move.
    """
    return bookings.find_slots(session, ctx, branch_id=branch_id, service_id=service_id, day=day,
                               employee_id=employee_id, customer_id=customer_id,
                               exclude_booking_id=exclude_booking_id)


@router.get("/availability/hours")
def availability_hours(branch_id: str, service_id: str, day: date, session: SessionDep, ctx: ContextDep,
                       customer_id: str | None = None, helper_id: Annotated[list[str] | None, Query(max_length=8)] = None) -> dict:
    """The day in one-hour boxes for each person trained for the service: free, or why not (booking dialog).

    ``helper_id`` (repeated): who else works on it, and has to be free too."""
    return bookings.day_hours(session, ctx, branch_id=branch_id, service_id=service_id, day=day, customer_id=customer_id,
                              helper_ids=helper_id)


@router.get("/bookings", response_model=list[BookingOut])
def list_bookings(branch_id: str, start_day: date, end_day: date, session: SessionDep, ctx: ContextDep,
                  employee_id: str | None = None, customer_id: str | None = None, status: str | None = None):
    return _shown(session, ctx, bookings.list_bookings(
        session, ctx, branch_id=branch_id, start_day=start_day, end_day=end_day,
        employee_id=employee_id, customer_id=customer_id, status=status))


@router.post("/bookings", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
def create_booking(body: BookingIn, response: Response, session: SessionDep, ctx: ContextDep):
    """Book (or hold) a slot. Retrying with the same idempotency_key returns the same booking (200)."""
    booking, created = bookings.create_booking(session, ctx, **body.model_dump())
    if not created:
        response.status_code = status.HTTP_200_OK
    return _out(booking)


@router.get("/bookings/{booking_id}", response_model=BookingOut)
def get_booking(booking_id: str, session: SessionDep, ctx: ContextDep):
    return _shown(session, ctx, [bookings.get_booking(session, ctx, booking_id)])[0]


@router.post("/bookings/{booking_id}/confirm", response_model=BookingOut)
def confirm(booking_id: str, body: VersionIn, session: SessionDep, ctx: ContextDep):
    return _out(bookings.confirm(session, ctx, booking_id, body.expected_version))


@router.post("/bookings/{booking_id}/cancel", response_model=BookingOut)
def cancel(booking_id: str, body: CancelIn, session: SessionDep, ctx: ContextDep):
    return _out(bookings.cancel(session, ctx, booking_id, body.reason, body.expected_version))


@router.post("/bookings/{booking_id}/reschedule", response_model=BookingOut)
def reschedule(booking_id: str, body: RescheduleIn, session: SessionDep, ctx: ContextDep):
    return _out(bookings.reschedule(session, ctx, booking_id, expected_version=body.expected_version,
                                    start_at=body.start_at, employee_id=body.employee_id, branch_id=body.branch_id,
                                    reason=body.reason))


@router.get("/bookings/{booking_id}/history")
def booking_history(booking_id: str, session: SessionDep, ctx: ContextDep) -> list[dict]:
    """Every change to the booking: created, moved (time, person, branch, with the reason), cancelled…"""
    rows = bookings.history(session, ctx, booking_id)
    customer_id = bookings.get_booking(session, ctx, booking_id).customer_id
    if customer_records.names(session, ctx, [customer_id], at_the_desk=True).get(customer_id) == customer_records.HIDDEN_NAME:
        rows = [{**r, "reason": None} for r in rows]
    return rows


@router.post("/bookings/{booking_id}/check-in", response_model=BookingOut)
def check_in(booking_id: str, session: SessionDep, ctx: ContextDep):
    return _out(bookings.check_in(session, ctx, booking_id))


@router.post("/bookings/{booking_id}/complete", response_model=BookingOut)
def complete(booking_id: str, session: SessionDep, ctx: ContextDep, body: CompleteIn | None = None):
    """Service done. Send ``charged_vnd`` when the customer paid something other than the list price."""
    people = body.model_dump(include={"assistant_employee_id", "sales_employee_id"} & body.model_fields_set) if body else {}
    booking = bookings.complete(session, ctx, booking_id, charged_vnd=body.charged_vnd if body else None,
                                plan_item_id=body.plan_item_id if body else None, **people)
    auto_invoices.after_change(session, ctx.organization_id, booking.branch_id, booking.customer_id)
    return _out(booking)


@router.post("/bookings/{booking_id}/people", response_model=BookingOut)
def set_people(booking_id: str, body: BookingPeopleIn, session: SessionDep, ctx: ContextDep):
    """Record the assistant and the customer care / collaborator credited on a booking (commission)."""
    return _out(bookings.set_people(session, ctx, booking_id, **body.model_dump(exclude_unset=True)))


@router.post("/bookings/{booking_id}/price", response_model=BookingOut)
def set_price(booking_id: str, body: PriceIn, session: SessionDep, ctx: ContextDep):
    """Enter the price of a visit still to be done, for a service without a fixed price."""
    return _out(bookings.set_price(session, ctx, booking_id, body.price_vnd))


@router.post("/bookings/{booking_id}/charged", response_model=BookingOut)
def set_charged(booking_id: str, body: ChargedIn, session: SessionDep, ctx: ContextDep):
    """Correct what the customer paid for a completed booking (refused once its commission month is closed)."""
    return _out(bookings.set_charged(session, ctx, booking_id, body.charged_vnd))


@router.post("/bookings/record", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
def record_service(body: RecordServiceIn, session: SessionDep, ctx: ContextDep):
    """Record a service already done (accountant, front desk: permission "revenue.record"): a completed visit with
    its price and discount; then PUT /bookings/{id}/staff for the people who took part."""
    booking = bookings.record_service(session, ctx, **body.model_dump())
    auto_invoices.after_change(session, ctx.organization_id, booking.branch_id, booking.customer_id)
    return _out(booking)


@router.post("/bookings/{booking_id}/no-show", response_model=BookingOut)
def no_show(booking_id: str, session: SessionDep, ctx: ContextDep):
    return _out(bookings.mark_no_show(session, ctx, booking_id))


@router.get("/bookings/{booking_id}/staff")
def get_staff(booking_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    """Who took part in the service, per role (tư vấn, thực hiện, giới thiệu, phụ tá, CTV), with each part."""
    return commissions.booking_staff(session, ctx, booking_id)


@router.put("/bookings/{booking_id}/staff")
def set_staff(booking_id: str, body: BookingStaffIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Record who took part: several people may share a role (60 / 40, or parts), one person may hold several."""
    return commissions.set_booking_staff(session, ctx, booking_id, [m.model_dump() for m in body.staff])


@router.get("/collaborators")
def list_collaborators(session: SessionDep, ctx: ContextDep) -> list[dict]:
    """Active collaborators (CTV): code and name."""
    return customer_records.collaborators(session, ctx)
