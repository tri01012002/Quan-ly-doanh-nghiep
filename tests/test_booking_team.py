"""Several people on one visit: a main person, other doctors / technicians and assistants."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import BookingReservation, BookingStaff, StaffNotification
from spa.services import bookings, calendar, commissions, employees, shifts
from tests.conftest import vn
from tests.test_booking_engine import DAY, book


@pytest.fixture
def crew(world):
    """Two assistants, who have no shift, beside Hoa and Mai."""
    for code, name in (("PT01", "Phụ Một"), ("PT02", "Phụ Hai")):
        world.employees[name] = employees.create_employee(world.session, world.owner, branch_id=world.branch_id, code=code,
                                                          full_name=name, department="assistant")
    return {name: e.id for name, e in world.employees.items()}


def helper(employee_id, role="performer"):
    return {"employee_id": employee_id, "role": role}


def taken(world, booking):
    return {k for (k,) in world.session.execute(select(BookingReservation.key).where(
        BookingReservation.booking_id == booking.id, BookingReservation.kind == "employee"))}


def full_team(world, crew, **kwargs):
    return book(world, kwargs.pop("at", vn(10)), employee_id=crew["Hoa"], helpers=[
        helper(crew["Mai"]), helper(crew["Phụ Một"], "assistant"), helper(crew["Phụ Hai"], "assistant")], **kwargs)


def test_everybody_on_the_visit_is_busy_and_shares_its_commission(world, crew):
    booking = full_team(world, crew)
    assert booking.employee_id == crew["Hoa"] and booking.assistant_employee_id == crew["Phụ Một"]
    assert taken(world, booking) == {crew[n] for n in ("Hoa", "Mai", "Phụ Một", "Phụ Hai")}
    roles = commissions.earners(world.session, [booking])[booking.id]
    assert dict(roles["performer"]) == {crew["Hoa"]: 5000, crew["Mai"]: 5000}
    assert dict(roles["assistant"]) == {crew["Phụ Một"]: 5000, crew["Phụ Hai"]: 5000}
    # Mai cannot be the main person elsewhere, the assistant cannot help elsewhere.
    with pytest.raises(Conflict) as exc:
        book(world, vn(10, 30), customer=1, employee_id=crew["Mai"])
    assert exc.value.code == "employee_busy"


def test_a_busy_helper_is_refused_by_name_and_nothing_is_booked(world, crew):
    book(world, vn(10), employee_id=crew["Hoa"], helpers=[helper(crew["Phụ Một"], "assistant")])
    with pytest.raises(Conflict) as exc:
        book(world, vn(10, 30), customer=1, employee_id=crew["Mai"], helpers=[helper(crew["Phụ Một"], "assistant")])
    assert exc.value.code == "helper_busy" and exc.value.details == {"employees": "Phụ Một"}
    assert book(world, vn(10, 30), customer=1, employee_id=crew["Mai"]).assistant_employee_id is None


def test_what_is_asked_for_is_checked(world, crew):
    for helpers, employee, error, code in (
            ([helper(crew["Mai"])], None, InvalidRequest, "lead_required"),
            ([helper(crew["Hoa"])], crew["Hoa"], InvalidRequest, "helper_twice"),
            ([helper(crew["Mai"]), helper(crew["Mai"], "assistant")], crew["Hoa"], InvalidRequest, "helper_twice"),
            ([helper("nobody")], crew["Hoa"], NotFound, "employee_not_found")):
        with pytest.raises(error) as exc:
            book(world, vn(10), employee_id=employee, helpers=helpers)
        assert exc.value.code == code


def test_same_request_again_is_the_same_booking_but_not_with_another_team(world, crew):
    first = full_team(world, crew, key="same-key-1")
    assert full_team(world, crew, key="same-key-1").id == first.id
    with pytest.raises(Conflict) as exc:
        book(world, vn(10), employee_id=crew["Hoa"], key="same-key-1")
    assert exc.value.code == "idempotency_key_reused"


def test_moving_takes_the_team_along(world, crew):
    booking = full_team(world, crew)
    moved = bookings.reschedule(world.session, world.owner, booking.id, expected_version=booking.version, start_at=vn(14))
    assert taken(world, moved) == {crew[n] for n in ("Hoa", "Mai", "Phụ Một", "Phụ Hai")}
    assert book(world, vn(10), customer=1, employee_id=crew["Mai"]).employee_id == crew["Mai"]
    # Not to a time one of them is busy.
    book(world, vn(12), customer=2, employee_id=crew["Mai"])
    with pytest.raises(Conflict) as exc:
        bookings.reschedule(world.session, world.owner, booking.id, expected_version=moved.version, start_at=vn(12),
                            employee_id=crew["Hoa"])
    assert exc.value.code == "helper_busy" and exc.value.details == {"employees": "Mai"}


def test_a_helper_becoming_the_main_person_counts_once(world, crew):
    booking = full_team(world, crew)
    moved = bookings.reschedule(world.session, world.owner, booking.id, expected_version=booking.version, start_at=vn(10),
                                employee_id=crew["Mai"])
    assert taken(world, moved) == {crew[n] for n in ("Mai", "Phụ Một", "Phụ Hai")}
    assert commissions.earners(world.session, [moved])[moved.id]["performer"] == [(crew["Mai"], 10000)]


def test_replacing_the_main_person_moves_their_part(world, crew):
    booking = book(world, vn(10), employee_id=crew["Hoa"], helpers=[helper(crew["Phụ Một"])])
    moved = bookings.reschedule(world.session, world.owner, booking.id, expected_version=booking.version, start_at=vn(10),
                                employee_id=crew["Mai"])
    assert dict(commissions.earners(world.session, [moved])[moved.id]["performer"]) == {crew["Mai"]: 5000, crew["Phụ Một"]: 5000}


def test_cancelling_frees_everybody_and_tells_them(world, crew):
    world.ctx_for("assistant", world.employees["Phụ Một"])
    booking = full_team(world, crew)
    bookings.cancel(world.session, world.owner, booking.id, "Khách bận")
    assert taken(world, booking) == set()
    titles = [t for (t,) in world.session.execute(select(StaffNotification.title).where(StaffNotification.booking_id == booking.id))]
    assert any(t.startswith("Bạn cùng làm") for t in titles) and any(t.startswith("Lịch đã hủy") for t in titles)
    assert full_team(world, crew, customer=1).id != booking.id


def test_changing_who_takes_part_takes_and_gives_back_their_time(world, crew):
    booking = book(world, vn(10), employee_id=crew["Hoa"])
    commissions.set_booking_staff(world.session, world.owner, booking.id, [
        {"role": "performer", "employee_id": crew["Hoa"]}, {"role": "performer", "employee_id": crew["Mai"]}])
    assert taken(world, booking) == {crew["Hoa"], crew["Mai"]}
    commissions.set_booking_staff(world.session, world.owner, booking.id, [{"role": "performer", "employee_id": crew["Hoa"]}])
    assert taken(world, booking) == {crew["Hoa"]}
    other = book(world, vn(10), customer=1, employee_id=crew["Mai"])
    with pytest.raises(Conflict) as exc:
        commissions.set_booking_staff(world.session, world.owner, booking.id, [
            {"role": "performer", "employee_id": crew["Hoa"]}, {"role": "assistant", "employee_id": crew["Mai"]}])
    assert exc.value.code == "helper_busy"
    assert taken(world, booking) == {crew["Hoa"]} and taken(world, other) == {crew["Mai"]}
    assert not world.session.execute(select(BookingStaff).where(BookingStaff.employee_id == crew["Mai"])).first()


def test_the_dialog_the_calendar_and_their_own_week_show_it(world, crew):
    booking = full_team(world, crew)
    day = bookings.day_hours(world.session, world.owner, branch_id=world.branch_id, service_id=world.facial.id, day=DAY)
    assert {e["full_name"]: e["on_shift"] for e in day["team"]} == {"Hoa": True, "Mai": True, "Phụ Một": False, "Phụ Hai": False}
    at = {h["hour"]: h["people"] for h in day["hours"]}
    assert at[10][crew["Mai"]]["state"] == "booked" and at[13][crew["Mai"]]["state"] == "free"
    book(world, vn(14), customer=1, employee_id=crew["Mai"])
    day = bookings.day_hours(world.session, world.owner, branch_id=world.branch_id, service_id=world.facial.id, day=DAY,
                             helper_ids=[crew["Mai"]])
    at = {h["hour"]: h["people"][crew["Hoa"]]["state"] for h in day["hours"]}
    assert at[14] == "helper_busy" and at[12] == "free"

    view = calendar.day_view(world.session, world.owner, branch_id=world.branch_id, day=DAY)
    assert [(p["full_name"], p["role"]) for p in view["bookings"][0]["team"]] == [
        ("Mai", "performer"), ("Phụ Một", "assistant"), ("Phụ Hai", "assistant")]
    assert {"Phụ Một", "Phụ Hai"} <= {e["full_name"] for e in view["employees"]}

    second = world.ctx_for("assistant", world.employees["Phụ Hai"])  # not the one in the booking's own field
    mine = shifts.week_of(world.session, second, start_day=DAY, days=1)
    assert [(b["id"], b["helping"]) for b in mine["days"][0]["bookings"]] == [(booking.id, True)]
    assert bookings.get_booking(world.session, second, booking.id).id == booking.id
