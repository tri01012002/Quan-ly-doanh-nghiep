from __future__ import annotations

from datetime import date

import pytest

from spa.errors import Conflict, Forbidden
from spa.services import attendance, bookings, reports
from tests.conftest import vn

DAY = date(2026, 12, 14)


def test_late_within_grace_is_not_late(world, clock):
    hoa = world.ctx_for("technician", world.employees["Hoa"])
    clock.set(vn(9, 4))
    record = attendance.check_in(world.session, hoa)
    assert record.late_minutes == 0 and record.shift_id is not None


def test_late_and_early_leave_are_recorded(world, clock):
    mai = world.ctx_for("technician", world.employees["Mai"])
    clock.set(vn(9, 20))
    record = attendance.check_in(world.session, mai)
    assert record.late_minutes == 20
    with pytest.raises(Conflict):
        attendance.check_in(world.session, mai)
    clock.set(vn(16, 30))
    record = attendance.check_out(world.session, mai)
    assert record.early_leave_minutes == 30


def test_staff_cannot_check_in_others_or_backdate(world, clock):
    hoa = world.ctx_for("technician", world.employees["Hoa"])
    clock.set(vn(9))
    with pytest.raises(Forbidden):
        attendance.check_in(world.session, hoa, employee_id=world.employees["Mai"].id)
    with pytest.raises(Forbidden):
        attendance.check_in(world.session, hoa, at=vn(8, 50))


def test_summary_counts_absence_late_and_missing_checkout(world, clock):
    clock.set(vn(9, 30))
    attendance.check_in(world.session, world.owner, employee_id=world.employees["Hoa"].id, method="manual")
    clock.set(vn(9, 0))
    attendance.check_in(world.session, world.owner, employee_id=world.employees["Mai"].id, method="manual")
    clock.set(vn(17, 0))
    attendance.check_out(world.session, world.owner, employee_id=world.employees["Mai"].id, method="manual")
    clock.set(vn(18, 0))
    rows = {r["full_name"]: r for r in attendance.summary(world.session, world.owner, branch_id=world.branch_id,
                                                         start_day=DAY, end_day=DAY)}
    assert rows["Hoa"]["late_count"] == 1 and rows["Hoa"]["late_minutes"] == 30
    assert rows["Hoa"]["missing_checkout"] == 1
    assert rows["Mai"]["worked_minutes"] == 480 and rows["Mai"]["late_count"] == 0
    assert rows["Tuấn"]["absent_shifts"] == 1 and rows["Lan"]["absent_shifts"] == 1


def _book(w, start, customer, **kwargs):
    booking, _ = bookings.create_booking(w.session, kwargs.pop("ctx", w.owner), branch_id=w.branch_id,
                                         customer_id=w.customers[customer].id, service_id=w.facial.id,
                                         start_at=start, idempotency_key=w.key(), **kwargs)
    return booking


def test_utilization_by_employee_and_hour(world):
    hoa = world.employees["Hoa"].id
    _book(world, vn(9), 0, employee_id=hoa)   # 60 + 15 buffer
    _book(world, vn(13), 1, employee_id=hoa)  # 60 + 15 buffer
    report = reports.utilization(world.session, world.owner, branch_id=world.branch_id, start_day=DAY, end_day=DAY)
    rows = {r["full_name"]: r for r in report["employees"]}
    assert rows["Hoa"]["shift_minutes"] == 480
    assert rows["Hoa"]["booked_minutes"] == 150
    assert rows["Hoa"]["utilization_pct"] == 31.2
    assert rows["Mai"]["booked_minutes"] == 0
    by_hour = {h["hour"]: h for h in report["by_hour"]}
    assert by_hour[9]["booked_minutes"] == 60 and by_hour[10]["booked_minutes"] == 15
    # Four people are on shift, but only the two technicians can be booked: reception and telesale don't count.
    assert by_hour[9]["shift_minutes"] == 120
    assert "Tuấn" not in rows and "Lan" not in rows
    assert report["shift_minutes"] == 960


def test_kpi_counts_revenue_returning_customers_and_show_up(world, clock):
    hoa = world.employees["Hoa"]
    telesale = world.ctx_for("telesale", world.employees["Tuấn"])
    receptionist = world.ctx_for("receptionist", world.employees["Lan"])
    first = _book(world, vn(9), 0, employee_id=hoa.id, ctx=telesale, channel="phone")
    second = _book(world, vn(11), 0, employee_id=hoa.id, ctx=telesale, channel="phone")
    missed = _book(world, vn(13), 1, employee_id=hoa.id, ctx=telesale, channel="messenger")
    clock.set(vn(14))
    for b in (first, second):
        bookings.check_in(world.session, receptionist, b.id)
        bookings.complete(world.session, receptionist, b.id)
    bookings.mark_no_show(world.session, receptionist, missed.id)

    report = reports.kpi(world.session, world.owner, branch_id=world.branch_id, start_day=DAY, end_day=DAY)
    perf = {r["full_name"]: r for r in report["performers"]}["Hoa"]
    assert perf["completed"] == 2 and perf["revenue_vnd"] == 1_000_000
    assert perf["no_show"] == 1 and perf["returning_customers"] == 1
    sales = {r["full_name"]: r for r in report["sales"]}["Tuấn"]
    assert sales["bookings"] == 3 and sales["showed_up"] == 2 and sales["no_show"] == 1
    assert sales["show_up_rate_pct"] == 66.7
    channels = {c["channel"]: c for c in report["channels"]}
    assert channels["phone"]["revenue_vnd"] == 1_000_000 and channels["messenger"]["completed"] == 0
    assert report["new_customers_by_source"] == {"facebook": 5}
