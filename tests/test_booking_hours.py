"""The day in one-hour boxes for the booking dialog, the coming bookings of Phân việc and the whole team's schedule."""

from __future__ import annotations

from datetime import timedelta

import pytest

from spa.errors import Conflict, Forbidden
from spa.services import assignments, bookings, leave, setup, shifts
from tests.conftest import vn

DAY = vn(9).date()


def _boxes(world, name, *, service=None, day=DAY, customer=None):
    out = bookings.day_hours(world.session, world.owner, branch_id=world.branch_id, service_id=(service or world.facial).id,
                             day=day, customer_id=customer.id if customer else None)
    person = world.employees[name].id
    return {h["hour"]: h["people"][person] for h in out["hours"]}, out


def _book(world, name, start, *, service=None, customer=0, back_to_back=False):
    booking, _ = bookings.create_booking(
        world.session, world.owner, branch_id=world.branch_id, customer_id=world.customers[customer].id,
        service_id=(service or world.facial).id, start_at=start, employee_id=world.employees[name].id, channel="phone",
        back_to_back=back_to_back, idempotency_key=world.key())
    return booking


def test_an_hour_with_a_customer_is_closed_and_the_next_one_stays_open(world, clock):
    _book(world, "Hoa", vn(10))
    boxes, out = _boxes(world, "Hoa")
    assert boxes[10]["state"] == "booked"
    # The hours next to it stay open and start on the hour, marked as having no cleaning time in between.
    for h in (9, 11):
        assert boxes[h] == {"state": "free", "start_at": vn(h), "end_at": vn(h + 1), "back_to_back": True}
    assert boxes[13]["back_to_back"] is False
    assert _boxes(world, "Mai")[0][10]["state"] == "free"
    assert {e["full_name"]: e["bookings"] for e in out["employees"]} == {"Hoa": 1, "Mai": 0}


def test_every_free_box_can_really_be_booked(world, clock):
    _book(world, "Hoa", vn(13, 30), service=world.laser)
    boxes, _ = _boxes(world, "Hoa")
    free = [h for h, b in boxes.items() if b["state"] == "free"]
    assert free and 13 not in free
    for h in free:
        booking = _book(world, "Hoa", boxes[h]["start_at"], customer=1, back_to_back=boxes[h]["back_to_back"])
        assert booking.end_at == boxes[h]["end_at"]
        bookings.cancel(world.session, world.owner, booking.id, reason="thử")


def test_a_whole_day_can_be_filled_hour_by_hour(world, clock):
    for n, h in enumerate(range(9, 17)):
        boxes, _ = _boxes(world, "Hoa")
        assert boxes[h]["state"] == "free" and boxes[h]["start_at"] == vn(h)
        _book(world, "Hoa", vn(h), customer=n % 5, back_to_back=boxes[h]["back_to_back"])
    assert {b["state"] for b in _boxes(world, "Hoa")[0].values()} == {"booked"}


def test_only_an_explicit_choice_skips_the_cleaning_time(world, clock):
    """The app, the chat and "anyone" keep the time between two customers; two visits never overlap."""
    _book(world, "Hoa", vn(10))
    with pytest.raises(Conflict) as refused:
        _book(world, "Hoa", vn(11), customer=1)
    assert refused.value.code == "employee_busy"
    starts = [s["start_at"] for s in bookings.find_slots(world.session, world.owner, branch_id=world.branch_id,
                                                         service_id=world.facial.id, day=DAY, employee_id=world.employees["Hoa"].id)]
    assert vn(11) not in starts and vn(11, 15) in starts
    with pytest.raises(Conflict):
        _book(world, "Hoa", vn(10, 30), customer=1, back_to_back=True)
    assert _book(world, "Hoa", vn(11), customer=1, back_to_back=True).start_at == vn(11)


def test_boxes_say_why_they_are_closed(world, clock):
    # 90 minutes do not fit in the last hour of the shift (9:00-17:00), nor before a customer at 12:00.
    world.facial.duration_minutes = 90
    world.session.commit()
    _book(world, "Hoa", vn(12), service=world.laser, customer=4)
    boxes, _ = _boxes(world, "Hoa")
    assert boxes[16]["state"] == boxes[11]["state"] == "too_short" and boxes[12]["state"] == "booked"
    assert boxes[10]["state"] == "free"
    # The customer has another booking at that hour, with someone else.
    _book(world, "Mai", vn(10), customer=2)
    assert _boxes(world, "Hoa", customer=world.customers[2])[0][10]["state"] == "customer_busy"
    assert _boxes(world, "Hoa", customer=world.customers[3])[0][10]["state"] == "free"
    # A day without a shift, and a day gone by.
    later, out = _boxes(world, "Hoa", day=DAY + timedelta(days=1))
    assert {b["state"] for b in later.values()} == {"off_shift"} and out["employees"][0]["on_shift"] is False
    past, _ = _boxes(world, "Hoa", day=DAY - timedelta(days=3))
    assert {b["state"] for b in past.values()} == {"past"}


def test_opening_hours_limit_the_boxes(world, clock):
    setup.update_branch(world.session, world.owner, world.branch_id, opening_hours={str(d): [["10:00", "15:00"]] for d in range(7)})
    boxes, _ = _boxes(world, "Hoa")
    assert list(boxes) == [10, 11, 12, 13, 14]
    assert boxes[10]["state"] == "free" and boxes[14]["state"] in ("closed", "too_short", "free")


def test_only_the_front_desk_sees_the_boxes(world, clock):
    ctx = world.ctx_for("technician", world.employees["Hoa"])
    with pytest.raises(Forbidden):
        bookings.day_hours(world.session, ctx, branch_id=world.branch_id, service_id=world.facial.id, day=DAY)


def test_the_queue_lists_every_coming_booking_of_the_day(world, clock):
    first, second = _book(world, "Hoa", vn(10)), _book(world, "Mai", vn(14), customer=1)
    out = assignments.queue(world.session, world.owner, branch_id=world.branch_id, day=DAY)
    assert [i["id"] for i in out["planned"]] == [first.id, second.id]
    assert out["planned"][0]["employee_name"] == "Hoa"
    assert assignments.queue(world.session, world.owner, branch_id=world.branch_id, day=DAY + timedelta(days=1))["planned"] == []
    moved = assignments.assign(world.session, world.owner, first.id, employee_id=world.employees["Mai"].id,
                               expected_version=out["planned"][0]["version"])
    assert moved.employee_id == world.employees["Mai"].id


def test_the_team_schedule_shows_shifts_leave_and_bookings(world, clock):
    _book(world, "Hoa", vn(10))
    request = leave.create_request(world.session, world.owner, employee_id=world.employees["Tuấn"].id, leave_type="unpaid",
                                   start_day=DAY + timedelta(days=1), end_day=DAY + timedelta(days=1))
    leave.approve(world.session, world.owner, request.id)
    out = shifts.team_schedule(world.session, world.owner, branch_id=world.branch_id, start_day=DAY - timedelta(days=2), days=7)
    rows = {e["full_name"]: {c["day"]: c for c in e["days"]} for e in out["employees"]}
    assert len(out["days"]) == 7 and rows["Hoa"][DAY]["bookings"] == 1
    assert rows["Hoa"][DAY]["shifts"][0]["start_at"] == vn(9) and rows["Hoa"][DAY - timedelta(days=1)]["shifts"] == []
    assert rows["Tuấn"][DAY + timedelta(days=1)]["leave"] == "unpaid"
    with pytest.raises(Forbidden):
        shifts.team_schedule(world.session, world.ctx_for("technician", world.employees["Hoa"]), branch_id=world.branch_id,
                             start_day=DAY)


def test_a_missed_visit_shows_in_the_week_but_takes_no_time(world, clock):
    booking = _book(world, "Hoa", vn(10))
    clock.set(vn(10, 30))
    bookings.mark_no_show(world.session, world.owner, booking.id)
    week = shifts.week_of(world.session, world.owner, start_day=DAY, days=1, employee_id=world.employees["Hoa"].id)
    assert week["days"][0]["bookings"][0]["status"] == "no_show" and week["booked_minutes"] == 0
