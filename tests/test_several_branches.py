"""Staff who take turns at two branches: booked only where that day's shift is."""

from __future__ import annotations

import pytest

from spa.errors import Conflict, InvalidRequest
from spa.models import AttendanceNetwork
from spa.services import bookings, calendar, catalog, employees, setup, shifts, staff_app
from tests.conftest import vn
from tests.test_booking_engine import book


@pytest.fixture
def two(world):
    """Hoa also works at Hai; her shift of the 15th is there, the one of the 14th at her own branch."""
    s, owner = world.session, world.owner
    world.hai = setup.create_branch(s, owner, name="Hai", timezone="Asia/Ho_Chi_Minh", address=None, phone=None).id
    catalog.create_resource(s, owner, branch_id=world.hai, name="Phòng Hai", resource_type="room")
    world.hoa, world.mai = world.employees["Hoa"], world.employees["Mai"]
    employees.update_employee(s, owner, world.hoa.id, also_branch_ids=[world.hai])
    shifts.create_shifts(s, owner, [
        {"employee_id": world.hoa.id, "branch_id": world.hai, "start_at": vn(9, day=15), "end_at": vn(18, day=15)},
        {"employee_id": world.mai.id, "start_at": vn(9, day=15), "end_at": vn(18, day=15)}])
    return world


def book_at_hai(world, start):
    booking, _ = bookings.create_booking(
        world.session, world.owner, branch_id=world.hai, customer_id=world.customers[0].id, service_id=world.facial.id,
        start_at=start, idempotency_key=world.key(), employee_id=world.hoa.id)
    return booking


def hours(world, branch_id, day):
    return bookings.day_hours(world.session, world.owner, branch_id=branch_id, service_id=world.facial.id, day=vn(1, day=day).date())


def on_shift(world, branch_id, day):
    return {e["full_name"]: e["on_shift"] for e in hours(world, branch_id, day)["employees"]}


def test_offered_only_where_the_shift_is(two):
    assert on_shift(two, two.hai, 15) == {"Hoa": True} and on_shift(two, two.hai, 14) == {"Hoa": False}
    assert on_shift(two, two.branch_id, 15)["Hoa"] is False and on_shift(two, two.branch_id, 14)["Hoa"] is True
    with pytest.raises(Conflict) as exc:
        book(two, vn(10, day=15), employee_id=two.hoa.id)
    assert exc.value.code == "employee_not_on_shift"
    assert book_at_hai(two, vn(10, day=15)).employee_id == two.hoa.id


def test_the_same_hour_is_not_sold_twice_at_two_branches(two):
    """Taken at one branch, she cannot help at the other, nor be put on a shift there."""
    book_at_hai(two, vn(10, day=15))
    with pytest.raises(Conflict) as exc:
        book(two, vn(10, day=15), customer=1, employee_id=two.mai.id, helpers=[{"employee_id": two.hoa.id, "role": "performer"}])
    assert exc.value.code == "helper_busy"
    with pytest.raises(Conflict) as exc:
        shifts.create_shifts(two.session, two.owner, [{"employee_id": two.hoa.id, "start_at": vn(12, day=15), "end_at": vn(20, day=15)}])
    assert exc.value.code == "shift_overlap"


def test_the_calendar_shows_visitors_on_their_days(two):
    def names(branch_id, day):
        return {e["full_name"] for e in calendar.day_view(two.session, two.owner, branch_id=branch_id, day=vn(1, day=day).date())["employees"]}
    assert names(two.hai, 15) == {"Hoa"} and names(two.hai, 14) == set() and "Hoa" in names(two.branch_id, 15)
    week = shifts.team_schedule(two.session, two.owner, branch_id=two.branch_id, start_day=vn(1, day=15).date(), days=1)
    hoa = next(e for e in week["employees"] if e["full_name"] == "Hoa")
    assert [s["branch_name"] for s in hoa["days"][0]["shifts"]] == ["Hai"]
    assert [s.branch_id for s in shifts.list_shifts(two.session, two.owner, branch_id=two.branch_id, start_day=vn(1, day=15).date(),
            end_day=vn(1, day=15).date(), employee_id=two.hoa.id, elsewhere=True)] == [two.hai]


def test_lists_and_what_is_refused(two):
    s, owner = two.session, two.owner
    assert [e.full_name for e in employees.list_employees(s, owner, branch_id=two.hai, visiting=True)] == ["Hoa"]
    assert employees.list_employees(s, owner, branch_id=two.hai) == []
    with pytest.raises(InvalidRequest) as exc:
        shifts.create_shifts(s, owner, [{"employee_id": two.mai.id, "branch_id": two.hai,
                                         "start_at": vn(9, day=16), "end_at": vn(12, day=16)}])
    assert exc.value.code == "employee_other_branch"
    with pytest.raises(Conflict) as exc:
        employees.update_employee(s, owner, two.hoa.id, also_branch_ids=[])
    assert exc.value.code == "branch_has_shifts"
    s.rollback()
    # Moving her file to Hai while she keeps working at the first one swaps the two.
    employees.update_employee(s, owner, two.hoa.id, branch_id=two.hai, also_branch_ids=[two.branch_id])
    row = employees.shown(s, owner, [two.hoa])[0]
    assert (row["branch_id"], row["also_branch_ids"]) == (two.hai, [two.branch_id])


def test_checking_in_on_the_network_of_the_branch_of_the_day(two, clock):
    s = two.session
    s.add(AttendanceNetwork(branch_id=two.branch_id, organization_id=two.owner.organization_id, addresses="1.2.3.4/32"))
    s.commit()
    clock.set(vn(9, day=14))
    assert staff_app._state_of(s, two.hoa, "9.9.9.9") == {"configured": True, "allowed": False}
    clock.set(vn(9, day=15))
    assert staff_app._state_of(s, two.hoa, "9.9.9.9")["configured"] is False  # Hai has no network set
    s.add(AttendanceNetwork(branch_id=two.hai, organization_id=two.owner.organization_id, addresses="5.6.7.8/32"))
    s.commit()
    assert staff_app._state_of(s, two.hoa, "5.6.7.8")["allowed"] is True
    assert staff_app._state_of(s, two.hoa, "9.9.9.9")["allowed"] is False
