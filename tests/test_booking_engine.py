from __future__ import annotations

import threading
from datetime import date

import pytest

from spa import db
from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.models import BookingReservation
from spa.services import bookings, catalog
from tests.conftest import vn

DAY = date(2026, 12, 14)


def book(w, start, customer=0, service=None, ctx=None, **kwargs):
    booking, _ = bookings.create_booking(
        w.session, ctx or w.owner, branch_id=w.branch_id, customer_id=w.customers[customer].id,
        service_id=(service or w.facial).id, start_at=start, idempotency_key=kwargs.pop("key", None) or w.key(), **kwargs,
    )
    return booking


def test_slots_stay_inside_shifts_and_on_the_grid(world):
    slots = bookings.find_slots(world.session, world.owner, branch_id=world.branch_id,
                                service_id=world.facial.id, day=DAY)
    starts = [s["start_at"] for s in slots]
    assert starts[0] == vn(9)
    # 60-minute service must end by 17:00.
    assert starts[-1] == vn(16)
    assert all(s.minute % 15 == 0 for s in starts)
    assert {e["full_name"] for e in slots[0]["employees"]} == {"Hoa", "Mai"}


def test_engine_spreads_work_and_rejects_when_staff_is_full(world):
    first = book(world, vn(10), customer=0)
    second = book(world, vn(10), customer=1)
    assert {first.employee_id, second.employee_id} == {world.employees["Hoa"].id, world.employees["Mai"].id}
    with pytest.raises(Conflict) as exc:
        book(world, vn(10), customer=2)
    assert exc.value.code == "employee_busy"


def test_shared_machine_is_a_bottleneck(world):
    book(world, vn(10), customer=0, service=world.laser)
    with pytest.raises(Conflict) as exc:
        book(world, vn(10), customer=1, service=world.laser)
    assert exc.value.code == "resource_unavailable"
    # The facial needs only a room, so it still fits.
    book(world, vn(10), customer=1)


def test_cleanup_buffer_blocks_the_employee(world):
    hoa = world.employees["Hoa"].id
    book(world, vn(9), employee_id=hoa)
    with pytest.raises(Conflict) as exc:
        book(world, vn(10), customer=1, employee_id=hoa)
    assert exc.value.code == "employee_busy"
    assert book(world, vn(10, 15), customer=1, employee_id=hoa).employee_id == hoa


def test_customer_cannot_be_double_booked(world):
    book(world, vn(10), customer=0)
    with pytest.raises(Conflict) as exc:
        book(world, vn(10, 30), customer=0)
    assert exc.value.code == "customer_busy"


def test_idempotent_retry_returns_same_booking(world):
    first, created = bookings.create_booking(world.session, world.owner, branch_id=world.branch_id,
                                             customer_id=world.customers[0].id, service_id=world.facial.id,
                                             start_at=vn(11), idempotency_key="retry-key-1")
    again, created_again = bookings.create_booking(world.session, world.owner, branch_id=world.branch_id,
                                                   customer_id=world.customers[0].id, service_id=world.facial.id,
                                                   start_at=vn(11), idempotency_key="retry-key-1")
    assert created and not created_again and again.id == first.id
    with pytest.raises(Conflict) as exc:
        bookings.create_booking(world.session, world.owner, branch_id=world.branch_id,
                                customer_id=world.customers[0].id, service_id=world.facial.id,
                                start_at=vn(12), idempotency_key="retry-key-1")
    assert exc.value.code == "idempotency_key_reused"


def test_hold_expires_and_frees_the_slot(world, clock):
    hoa = world.employees["Hoa"].id
    held = book(world, vn(10), employee_id=hoa, hold=True, channel="ai_agent")
    assert held.status == "held"
    clock.advance(minutes=11)
    assert bookings.effective_status(held) == "expired"
    # Someone else can now take the slot ...
    book(world, vn(10), customer=1, employee_id=hoa)
    # ... and the stale hold can no longer be confirmed.
    with pytest.raises(Conflict) as exc:
        bookings.confirm(world.session, world.owner, held.id)
    assert exc.value.code == "hold_expired"


def test_confirm_hold_in_time(world, clock):
    held = book(world, vn(10), hold=True)
    clock.advance(minutes=5)
    confirmed = bookings.confirm(world.session, world.owner, held.id, expected_version=1)
    assert confirmed.status == "confirmed" and confirmed.hold_expires_at is None
    clock.advance(minutes=30)
    assert bookings.effective_status(confirmed) == "confirmed"


def test_reschedule_checks_version_and_moves_reservations(world):
    hoa = world.employees["Hoa"].id
    booking = book(world, vn(10), employee_id=hoa)
    with pytest.raises(Conflict) as exc:
        bookings.reschedule(world.session, world.owner, booking.id, expected_version=99, start_at=vn(14))
    assert exc.value.code == "version_mismatch"
    moved = bookings.reschedule(world.session, world.owner, booking.id, expected_version=1, start_at=vn(14),
                                employee_id=hoa)
    assert moved.start_at == vn(14) and moved.version == 2
    # The old time is free again for Hoa.
    book(world, vn(10), customer=1, employee_id=hoa)
    # Rescheduling onto its own current time is fine (own reservations are ignored).
    bookings.reschedule(world.session, world.owner, booking.id, expected_version=2, start_at=vn(14, 15),
                        employee_id=hoa)


def test_cancel_releases_reservations(world):
    hoa = world.employees["Hoa"].id
    booking = book(world, vn(10), employee_id=hoa)
    bookings.cancel(world.session, world.owner, booking.id, reason="Khách bận")
    rows = world.session.query(BookingReservation).filter_by(booking_id=booking.id).count()
    assert rows == 0
    book(world, vn(10), customer=1, employee_id=hoa)


def test_rejects_unqualified_and_off_shift(world):
    with pytest.raises(InvalidRequest) as exc:
        book(world, vn(10), employee_id=world.employees["Lan"].id)
    assert exc.value.code == "employee_not_qualified"
    with pytest.raises(Conflict) as exc:
        book(world, vn(16, 30))  # would end 17:30, after the shift
    assert exc.value.code == "employee_not_on_shift"
    with pytest.raises(InvalidRequest) as exc:
        book(world, vn(6))  # before "now"
    assert exc.value.code == "start_too_soon"


def test_every_offered_slot_can_be_booked(world):
    book(world, vn(9), customer=0)
    book(world, vn(9), customer=1, service=world.laser)
    slots = bookings.find_slots(world.session, world.owner, branch_id=world.branch_id,
                                service_id=world.laser.id, day=DAY, customer_id=world.customers[2].id)
    starts = [s["start_at"] for s in slots]
    assert vn(9) not in starts  # machine is taken
    assert starts[0] == vn(9, 30)
    # Each offered slot is accepted by the engine (booked, then cancelled to restore the calendar).
    for slot in slots:
        try:
            taken = book(world, slot["start_at"], customer=2, service=world.laser)
        except Conflict as exc:  # pragma: no cover - would mean search and booking disagree
            pytest.fail(f"offered slot {slot['start_at']} was rejected: {exc.code}")
        bookings.cancel(world.session, world.owner, taken.id, reason="test")


def test_status_flow_and_permissions(world, clock):
    hoa, mai = world.employees["Hoa"], world.employees["Mai"]
    booking = book(world, vn(10), employee_id=hoa.id)
    with pytest.raises(Conflict) as exc:
        bookings.mark_no_show(world.session, world.owner, booking.id)
    assert exc.value.code == "not_started"
    receptionist = world.ctx_for("receptionist", world.employees["Lan"])
    bookings.check_in(world.session, receptionist, booking.id)
    mai_ctx = world.ctx_for("technician", mai)
    with pytest.raises(Forbidden):
        bookings.complete(world.session, mai_ctx, booking.id)
    hoa_ctx = world.ctx_for("technician", hoa)
    done = bookings.complete(world.session, hoa_ctx, booking.id)
    assert done.status == "completed"
    with pytest.raises(Conflict):
        bookings.cancel(world.session, world.owner, booking.id, reason=None)
    # Technicians only see their own bookings.
    assert [b.id for b in bookings.list_bookings(world.session, mai_ctx, branch_id=world.branch_id,
                                                  start_day=DAY, end_day=DAY)] == []


def test_telesale_gets_sales_credit_and_cannot_edit_catalog(world):
    telesale = world.ctx_for("telesale", world.employees["Tuấn"])
    booking = book(world, vn(13), ctx=telesale, channel="phone")
    assert booking.sales_employee_id == world.employees["Tuấn"].id
    with pytest.raises(Forbidden):
        catalog.create_service(world.session, telesale, code="X", name="X", category="spa",
                               duration_minutes=30, resource_types=[])


def test_concurrent_requests_for_last_slot_only_one_wins(world):
    hoa = world.employees["Hoa"].id
    customers = [c.id for c in world.customers]
    results: list[str] = []
    lock = threading.Lock()

    def attempt(i: int) -> None:
        with db.SessionLocal() as session:
            try:
                bookings.create_booking(session, world.owner, branch_id=world.branch_id, customer_id=customers[i],
                                        service_id=world.facial.id, start_at=vn(15), employee_id=hoa,
                                        idempotency_key=f"race-{i:04d}")
                outcome = "ok"
            except Conflict as exc:
                outcome = exc.code
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=attempt, args=(i,)) for i in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("ok") == 1
    assert sorted(set(results) - {"ok"}) == ["employee_busy"]
