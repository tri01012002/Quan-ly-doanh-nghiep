"""Work by category: category leads, the assignment queue, staff notifications and "Đã nhận việc"."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from spa.errors import Forbidden, NotFound
from spa.main import create_app
from spa.models import ConfigChange, StaffNotification
from spa.services import assignments, bookings, customer_app, notifications
from tests.conftest import vn
from tests.test_customer_app import _open, _sign_in


def _bell(w, ctx) -> list[tuple[str, str]]:
    return [(n["kind"], n["title"]) for n in notifications.list_mine(w.session, ctx)["items"]]


def _kinds(w, ctx) -> list[str]:
    return [kind for kind, _ in _bell(w, ctx)]


def _staff(w):
    hoa = w.ctx_for("technician", w.employees["Hoa"])
    mai = w.ctx_for("technician", w.employees["Mai"])
    desk = w.ctx_for("receptionist", w.employees["Lan"])
    return hoa, mai, desk


def test_customer_booking_anyone_goes_to_the_category_lead(world, clock):
    w = world
    clock.set(vn(7))
    _open(w)
    hoa, mai, desk = _staff(w)
    lead = w.ctx_for("doctor")  # a lead need not be front desk
    assignments.set_leads(w.session, w.owner, "spa", [lead.user_id])
    me, _ = _sign_in(w, w.customers[0].phone)

    booking = customer_app.book(w.session, me, branch_id=w.branch_id, service_id=w.facial.id, start_at=vn(10),
                                employee_id=None, note="Da nhạy cảm", idempotency_key="key-10001")
    assert booking.needs_assignment
    picked, other = (hoa, mai) if booking.employee_id == w.employees["Hoa"].id else (mai, hoa)
    # The person the system picked hears at once (marked provisional); the lead gets it to check.
    assert _kinds(w, picked) == ["new_booking"]
    assert "Tạm xếp" in notifications.list_mine(w.session, picked)["items"][0]["body"]
    assert _kinds(w, lead) == ["to_assign"]
    assert _kinds(w, desk) == []  # the category has a lead: the front desk is not bothered

    queue = assignments.queue(w.session, lead, branch_id=w.branch_id)
    assert [i["id"] for i in queue["to_assign"]] == [booking.id] and queue["categories"] == ["spa"]
    options = assignments.candidates(w.session, lead, booking.id)
    assert options[0]["current"] and {o["id"] for o in options} == {w.employees["Hoa"].id, w.employees["Mai"].id}

    # Someone who leads nothing, or another category, cannot see or change it.
    with pytest.raises(Forbidden):
        assignments.queue(w.session, other, branch_id=w.branch_id)
    laser_lead = w.ctx_for("technician")
    assignments.set_leads(w.session, w.owner, "aesthetic", [laser_lead.user_id])
    with pytest.raises(Forbidden):
        assignments.candidates(w.session, laser_lead, booking.id)

    # The lead gives it to the other technician: both are told, the queue empties.
    moved = assignments.assign(w.session, lead, booking.id, employee_id=options[1]["id"],
                               expected_version=booking.version)
    assert moved.employee_id == options[1]["id"] and not moved.needs_assignment
    assert _kinds(w, picked) == ["taken_away", "new_booking"]
    assert _kinds(w, other) == ["assigned"]
    assert assignments.queue(w.session, lead, branch_id=w.branch_id)["to_assign"] == []


def test_keep_the_pick_and_fallback_without_a_lead(world, clock):
    w = world
    clock.set(vn(7))
    _open(w)
    hoa, mai, desk = _staff(w)
    manager = w.ctx_for("manager")
    me, _ = _sign_in(w, w.customers[1].phone)
    booking = customer_app.book(w.session, me, branch_id=w.branch_id, service_id=w.laser.id, start_at=vn(11),
                                employee_id=None, note=None, idempotency_key="key-20001")
    # No lead for the category: the front desk and managers get it, the owner is not woken.
    assert _kinds(w, desk) == ["to_assign"] and _kinds(w, manager) == ["to_assign"]
    assert _kinds(w, w.owner) == []
    picked = hoa if booking.employee_id == w.employees["Hoa"].id else mai
    kept = assignments.assign(w.session, desk, booking.id, employee_id=booking.employee_id,
                              expected_version=booking.version)
    assert not kept.needs_assignment
    assert _kinds(w, picked) == ["assigned", "new_booking"]

    # A customer who picks the person themself skips the queue.
    chosen = customer_app.book(w.session, me, branch_id=w.branch_id, service_id=w.facial.id, start_at=vn(14),
                               employee_id=w.employees["Mai"].id, note=None, idempotency_key="key-20002")
    assert not chosen.needs_assignment


def test_staff_are_told_and_accept_their_work(world, clock):
    w = world
    clock.set(vn(7))
    _open(w)
    hoa, mai, desk = _staff(w)
    booking, _ = bookings.create_booking(w.session, desk, branch_id=w.branch_id, customer_id=w.customers[2].id,
                                         service_id=w.facial.id, start_at=vn(13), idempotency_key=w.key(),
                                         employee_id=w.employees["Hoa"].id, channel="phone")
    assert not booking.needs_assignment  # the front desk chose: nothing to check
    assert _kinds(w, hoa) == ["new_booking"] and _kinds(w, desk) == []  # never told about your own change

    # Not accepted yet: on the lead's list for the next 24 hours.
    queue = assignments.queue(w.session, desk, branch_id=w.branch_id)
    assert [i["id"] for i in queue["not_accepted"]] == [booking.id]
    with pytest.raises(Forbidden):
        assignments.accept(w.session, mai, booking.id)
    assert assignments.accept(w.session, hoa, booking.id).accepted_at is not None
    assert assignments.queue(w.session, desk, branch_id=w.branch_id)["not_accepted"] == []

    # Moving it clears the acceptance and tells Hoa again.
    booking = bookings.reschedule(w.session, desk, booking.id, expected_version=booking.version + 0,
                                  start_at=vn(14), employee_id=w.employees["Hoa"].id)
    assert booking.accepted_at is None and _kinds(w, hoa)[0] == "changed"

    # The bell: unread count, mark read.
    assert notifications.list_mine(w.session, hoa)["unread"] == 2
    notifications.mark_read(w.session, hoa, None)
    assert notifications.list_mine(w.session, hoa)["unread"] == 0
    assert notifications.list_mine(w.session, mai)["items"] == []  # only your own

    # Cancelled from the app by the customer: the performer and the category's people hear.
    me, _ = _sign_in(w, w.customers[3].phone)
    app_booking = customer_app.book(w.session, me, branch_id=w.branch_id, service_id=w.facial.id, start_at=vn(16),
                                    employee_id=w.employees["Mai"].id, note=None, idempotency_key="key-30001")
    customer_app.cancel(w.session, me, app_booking.id, "Bận việc")
    assert _kinds(w, mai)[:2] == ["cancelled", "new_booking"]
    assert "Bận việc" in notifications.list_mine(w.session, mai)["items"][0]["body"]
    assert _kinds(w, desk)[0] == "customer_change"


def test_leads_are_set_by_the_owner_and_logged(world):
    w = world
    manager = w.ctx_for("manager")
    hoa = w.ctx_for("technician", w.employees["Hoa"])
    with pytest.raises(Forbidden):
        assignments.set_leads(w.session, manager, "massage", [hoa.user_id])
    with pytest.raises(NotFound):
        assignments.set_leads(w.session, w.owner, "massage", ["no-such-user"])
    out = assignments.set_leads(w.session, w.owner, "massage", [hoa.user_id])
    assert [lead["user_id"] for lead in out["categories"]["massage"]] == [hoa.user_id]
    assert assignments.my_categories(w.session, hoa) == {"massage"}
    assert assignments.my_categories(w.session, manager) is None
    labels = w.session.execute(select(ConfigChange.entity_label).where(
        ConfigChange.entity_type == "category_lead")).scalars().all()
    assert labels and "Massage" in labels[0]
    assignments.set_leads(w.session, w.owner, "massage", [])
    assert assignments.my_categories(w.session, hoa) == set()


def test_old_notifications_are_pruned(world, clock):
    w = world
    clock.set(vn(7))
    hoa, _, desk = _staff(w)
    bookings.create_booking(w.session, desk, branch_id=w.branch_id, customer_id=w.customers[0].id,
                            service_id=w.facial.id, start_at=vn(13), idempotency_key=w.key(),
                            employee_id=w.employees["Hoa"].id)
    clock.advance(days=notifications.RETENTION_DAYS + 1)
    notifications.prune(w.session)
    assert w.session.execute(select(StaffNotification)).scalars().all() == []


def test_routes_exist():
    paths = set(create_app().openapi()["paths"])
    for path in ("/api/v1/notifications", "/api/v1/notifications/read", "/api/v1/work/me", "/api/v1/work/queue",
                 "/api/v1/work/bookings/{booking_id}/assign", "/api/v1/bookings/{booking_id}/accept",
                 "/api/v1/work/leads/{category}"):
        assert path in paths
