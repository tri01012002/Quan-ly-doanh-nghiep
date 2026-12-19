"""An employee's own working week: shifts, bookings and leave."""

from __future__ import annotations

from datetime import date

import pytest

from spa.errors import Forbidden, NotFound
from spa.services import bookings, leave, shifts
from tests.conftest import vn


def test_my_week_shows_shifts_bookings_and_leave(world, clock):
    w = world
    clock.set(vn(8))
    hoa = w.employees["Hoa"]
    tech = w.ctx_for("technician", hoa)
    bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id,
                            service_id=w.facial.id, start_at=vn(10), employee_id=hoa.id, idempotency_key=w.key())
    shifts.create_shifts(w.session, w.owner, [{"employee_id": hoa.id, "start_at": vn(13, day=16),
                                               "end_at": vn(20, day=16)}])
    request = leave.create_request(w.session, w.owner, employee_id=hoa.id, leave_type="annual",
                                   start_day=date(2026, 12, 18), end_day=date(2026, 12, 18), reason=None)
    leave.approve(w.session, w.owner, request.id)

    week = shifts.week_of(w.session, tech, start_day=date(2026, 12, 14))
    assert week["employee"]["full_name"] == "Hoa" and len(week["days"]) == 7
    monday, _, wednesday, _, friday = week["days"][:5]
    assert [(b["service_name"], b["customer_name"]) for b in monday["bookings"]] == [("Chăm sóc da", "Khách 1")]
    assert monday["shift_minutes"] == 8 * 60 and monday["booked_minutes"] == 60
    assert wednesday["shift_minutes"] == 7 * 60 and not wednesday["bookings"]
    assert friday["leave"] == "annual"
    assert week["shift_minutes"] == 15 * 60

    # Staff see only their own; managers anyone's; an account with no employee gets a clear error.
    with pytest.raises(Forbidden):
        shifts.week_of(w.session, tech, start_day=date(2026, 12, 14), employee_id=w.employees["Mai"].id)
    other = shifts.week_of(w.session, w.ctx_for("manager"), start_day=date(2026, 12, 14),
                           employee_id=w.employees["Mai"].id)
    assert other["employee"]["full_name"] == "Mai" and other["shift_minutes"] == 8 * 60
    with pytest.raises(NotFound) as err:
        shifts.week_of(w.session, w.owner, start_day=date(2026, 12, 14))
    assert err.value.code == "no_employee"


def test_managers_arrange_shifts_of_their_branch(world, clock):
    from dataclasses import replace

    from spa.services import setup

    w = world
    clock.set(vn(8))
    manager = w.ctx_for("manager")
    hoa = w.employees["Hoa"].id
    [shift] = shifts.create_shifts(w.session, manager, [{"employee_id": hoa, "start_at": vn(9, day=17),
                                                        "end_at": vn(17, day=17)}])
    assert shifts.cancel_shift(w.session, manager, shift.id).status == "cancelled"
    # A manager limited to another branch cannot touch this branch's staff; other staff cannot at all.
    other = setup.create_branch(w.session, w.owner, name="Chi nhánh 2", timezone="Asia/Ho_Chi_Minh", address=None,
                                phone=None)
    elsewhere = replace(manager, branch_id=other.id)
    with pytest.raises(Forbidden):
        shifts.create_shifts(w.session, elsewhere, [{"employee_id": hoa, "start_at": vn(9, day=18),
                                                    "end_at": vn(17, day=18)}])
    with pytest.raises(Forbidden):
        shifts.create_shifts(w.session, w.ctx_for("receptionist"), [{"employee_id": hoa, "start_at": vn(9, day=18),
                                                                     "end_at": vn(17, day=18)}])
