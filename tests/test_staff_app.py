from __future__ import annotations

import base64
from datetime import date

import pytest
from fastapi.testclient import TestClient

from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.main import app
from spa.models import Branch, Shift, User
from spa.security import issue_token
from spa.services import attendance, bookings, notifications, staff_app
from tests.conftest import vn

WEEK, NEXT = date(2026, 12, 14), date(2026, 12, 21)


def _planned(w, name, day):
    return [s for s in w.session.query(Shift).filter_by(employee_id=w.employees[name].id, status="planned")
            if s.start_at.astimezone(vn(0).tzinfo).date() == day]


def test_five_minutes_of_grace(world, clock):
    hoa, mai = (world.ctx_for("technician", world.employees[n]) for n in ("Hoa", "Mai"))
    clock.set(vn(9, 5))
    assert attendance.check_in(world.session, hoa).late_minutes == 0
    clock.set(vn(9, 6))
    assert attendance.check_in(world.session, mai).late_minutes == 6


def test_own_attendance_only(world, clock):
    hoa, mai = (world.ctx_for("technician", world.employees[n]) for n in ("Hoa", "Mai"))
    clock.set(vn(9))
    attendance.check_in(world.session, hoa)
    assert len(staff_app.my_attendance(world.session, hoa, start_day=WEEK, end_day=WEEK)) == 1
    assert staff_app.my_attendance(world.session, mai, start_day=WEEK, end_day=WEEK) == []


def test_network_blocks_other_networks(world, clock):
    s, hoa = world.session, world.ctx_for("technician", world.employees["Hoa"])
    assert staff_app.my_network(s, hoa, "1.2.3.4") == {"configured": False, "allowed": False}
    staff_app.require_network(s, hoa, None, "app", "1.2.3.4")  # not set up: the website works as before
    with pytest.raises(Forbidden):
        staff_app.set_networks(s, hoa, branch_id=world.branch_id, addresses="1.2.3.4", ip=None)
    for bad in ("abc", "0.0.0.0/0", "10.0.0.0/8"):
        with pytest.raises(InvalidRequest):
            staff_app.set_networks(s, world.owner, branch_id=world.branch_id, addresses=bad, ip=None)
    staff_app.set_networks(s, world.owner, branch_id=world.branch_id, addresses="1.2.3.4 5.6.7.0/24", ip=None)
    assert staff_app.my_network(s, hoa, "5.6.7.9")["allowed"] and staff_app.my_network(s, hoa, "::ffff:1.2.3.4")["allowed"]
    for bad in ("9.9.9.9", None, "x"):
        with pytest.raises(Forbidden):
            staff_app.require_network(s, hoa, hoa.employee_id, "app", bad)
    staff_app.require_network(s, world.owner, hoa.employee_id, "manual", "9.9.9.9")
    staff_app.set_networks(s, world.owner, branch_id=world.branch_id, addresses="", ip=None)
    assert not staff_app.my_network(s, hoa, "1.2.3.4")["configured"]


def test_check_in_route_uses_the_network(world, clock):
    hoa = world.ctx_for("technician", world.employees["Hoa"])
    client = TestClient(app)  # its address, "testclient", is on no network
    token = issue_token(hoa.user_id, version=world.session.get(User, hoa.user_id).token_version)
    head = {"Authorization": f"Bearer {token}"}
    staff_app.set_networks(world.session, world.owner, branch_id=world.branch_id, addresses="1.2.3.4", ip=None)
    r = client.post("/api/v1/attendance/check-in", json={"method": "app"}, headers=head)
    assert r.status_code == 403 and r.json()["error"]["code"] == "network_not_allowed"
    assert client.get("/api/v1/attendance/network", headers=head).json() == {"configured": True, "allowed": False}


def test_week_request_becomes_shifts(world, clock):
    s, hoa, manager = world.session, world.ctx_for("technician", world.employees["Hoa"]), world.ctx_for("manager")
    off = [date(2026, 12, 23), date(2026, 12, 27)]
    out = staff_app.save_week_request(s, hoa, week=NEXT, off=off, note=" việc nhà ")
    assert (out["status"], out["off"], out["note"]) == ("pending", off, "việc nhà")
    assert notifications.list_mine(s, manager)["unread"] == 1
    assert [r["employee_name"] for r in staff_app.list_week_requests(s, manager, branch_id=world.branch_id)] == ["Hoa"]
    with pytest.raises(Forbidden):
        staff_app.approve_week(s, hoa, out["id"])
    done = staff_app.approve_week(s, manager, out["id"])
    assert (done["status"], done["added"]) == ("approved", 5) and not _planned(world, "Hoa", off[0])
    shift, = _planned(world, "Hoa", NEXT)
    assert (shift.start_at, shift.end_at) == (vn(8, 0, 21), vn(17, 30, 21))
    assert notifications.list_mine(s, hoa)["items"][0]["title"] == "Lịch làm việc đã được duyệt"
    with pytest.raises(Conflict):
        staff_app.reject_week(s, manager, out["id"])
    # changed afterwards: back to waiting; approving moves the shifts
    staff_app.save_week_request(s, hoa, week=NEXT, off=[date(2026, 12, 21)], note=None)
    done = staff_app.approve_week(s, manager, out["id"])
    assert (done["added"], done["cancelled"]) == (2, 1) and not _planned(world, "Hoa", NEXT)


def test_week_request_limits(world, clock):
    s, hoa = world.session, world.ctx_for("technician", world.employees["Hoa"])
    for week, off in ((date(2026, 12, 22), []), (date(2026, 12, 7), []), (date(2027, 1, 18), []),
                      (NEXT, [date(2026, 12, 20)]), (WEEK, [WEEK])):  # not Monday, past, too far, outside, today
        with pytest.raises(InvalidRequest):
            staff_app.save_week_request(s, hoa, week=week, off=off, note=None)
    assert staff_app.my_week_request(s, hoa, NEXT) is None


def test_day_off_with_a_booking_is_refused(world, clock):
    s, mai = world.session, world.ctx_for("technician", world.employees["Mai"])
    first = staff_app.save_week_request(s, mai, week=NEXT, off=[], note=None)
    staff_app.approve_week(s, world.owner, first["id"])
    bookings.create_booking(s, world.owner, branch_id=world.branch_id, customer_id=world.customers[0].id,
                            service_id=world.facial.id, start_at=vn(10, 0, 22), employee_id=mai.employee_id,
                            idempotency_key=world.key())
    again = staff_app.save_week_request(s, mai, week=NEXT, off=[date(2026, 12, 22)], note=None)
    with pytest.raises(Conflict):
        staff_app.approve_week(s, world.owner, again["id"])
    s.rollback()
    assert len(_planned(world, "Mai", date(2026, 12, 22))) == 1


def test_photo(world, clock):
    s, hoa, mai = world.session, *(world.ctx_for("technician", world.employees[n]) for n in ("Hoa", "Mai"))
    photo = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff" + b"0" * 50).decode()
    for bad in ("data:image/svg+xml;base64,PHN2Zz4=", "data:image/jpeg;base64,PHN2Zz4=", "https://x/y.jpg"):
        with pytest.raises(InvalidRequest):
            staff_app.set_photo(s, hoa, bad)
    assert staff_app.set_photo(s, hoa, photo) == {"photo": photo} and staff_app.my_photo(s, mai) == {"photo": None}
    assert staff_app.set_photo(s, hoa, None) == {"photo": None}


def test_half_days(world, clock):
    s, hoa = world.session, world.ctx_for("technician", world.employees["Hoa"])
    tue, wed = date(2026, 12, 22), date(2026, 12, 23)
    for bad in ({"off": [tue], "half": {tue: "am"}}, {"off": [], "half": {tue: "x"}}, {"off": [], "half": {WEEK: "am"}}):
        with pytest.raises(InvalidRequest):
            staff_app.save_week_request(s, hoa, week=NEXT, note=None, **bad)
    ask = lambda half: staff_app.save_week_request(s, hoa, week=NEXT, off=[], half=half, note=None)  # noqa: E731
    out = ask({tue: "pm", wed: "am"})
    assert out["half"] == {tue: "pm", wed: "am"}
    assert "chỉ làm sáng thứ Tư; chỉ làm chiều thứ Ba" in notifications.list_mine(s, world.owner)["items"][0]["body"]
    assert staff_app.approve_week(s, world.owner, out["id"])["added"] == 7
    shift, = _planned(world, "Hoa", tue)
    assert (shift.start_at, shift.end_at) == (vn(13, 30, 22), vn(17, 30, 22))
    # the afternoon is its own check-in, late only from 13:30
    clock.set(vn(13, 31, 22))
    record = attendance.check_in(s, hoa)
    assert (record.shift_id, record.late_minutes) == (shift.id, 0)
    mine, = staff_app.my_attendance(s, hoa, start_day=tue, end_day=tue)
    assert mine["shift_start_at"] == vn(13, 30, 22)
    # half days changed later: the morning becomes the whole day
    done = staff_app.approve_week(s, world.owner, ask({tue: "pm"})["id"])
    assert (done["added"], done["cancelled"]) == (1, 1)
    assert _planned(world, "Hoa", wed)[0].end_at == vn(17, 30, 23)


def test_half_day_with_a_booking_in_the_other_half(world, clock):
    s, mai = world.session, world.ctx_for("technician", world.employees["Mai"])
    tue = date(2026, 12, 22)
    staff_app.approve_week(s, world.owner, staff_app.save_week_request(s, mai, week=NEXT, off=[], note=None)["id"])
    bookings.create_booking(s, world.owner, branch_id=world.branch_id, customer_id=world.customers[0].id,
                            service_id=world.facial.id, start_at=vn(10, 0, 22), employee_id=mai.employee_id,
                            idempotency_key=world.key())
    ask = lambda part: staff_app.save_week_request(s, mai, week=NEXT, off=[], half={tue: part}, note=None)["id"]  # noqa: E731
    with pytest.raises(Conflict):
        staff_app.approve_week(s, world.owner, ask("pm"))
    assert _planned(world, "Mai", tue)[0].end_at == vn(17, 30, 22)
    staff_app.approve_week(s, world.owner, ask("am"))
    assert _planned(world, "Mai", tue)[0].end_at == vn(12, 0, 22)


def test_half_day_is_half_a_workday_and_the_month_has_its_own_standard(world, clock):
    from spa.services import payroll, timesheet, workdays
    s, hoa, manager = world.session, world.ctx_for("technician", world.employees["Hoa"]), world.ctx_for("manager")
    tue, wed = date(2026, 12, 22), date(2026, 12, 23)
    out = staff_app.save_week_request(s, hoa, week=NEXT, off=[], half={tue: "pm", wed: "am"}, note=None)
    assert (out["off_units"], out["over"]) == (1, 0)  # two halves are the week's day off
    staff_app.approve_week(s, manager, out["id"])
    over = staff_app.save_week_request(s, hoa, week=NEXT, off=[date(2026, 12, 27)], half={tue: "pm", wed: "am"}, note=None)
    assert (over["off_units"], over["over"]) == (2, 1)
    assert "nghỉ 2 ngày, quá 1 ngày" in notifications.list_mine(s, world.owner)["items"][0]["body"]
    for day, hour in ((21, 8), (22, 13.5), (23, 8)):
        clock.set(vn(int(hour), int(hour % 1 * 60), day))
        attendance.check_in(s, hoa)
        clock.set(vn(int(hour) + 4, int(hour % 1 * 60), day))
        attendance.check_out(s, hoa)
    first, last = date(2026, 12, 1), date(2026, 12, 31)
    codes = {d: e["code"] for d, e in timesheet.days(s, hoa.organization_id, s.get(Branch, world.branch_id), first, last)[hoa.employee_id].items()}
    assert (codes[NEXT], codes[tue], codes[wed]) == ("work", "half", "half")
    assert staff_app.my_month(s, hoa, "2026-12") == {"month": "2026-12", "workdays": 26, "worked_units": 2, "paid_units": 2}

    payroll.set_pay(s, world.owner, hoa.employee_id, pay_type="monthly", base_salary_vnd=5_200_000)
    pay = lambda: next(x for x in payroll.statement(s, world.owner, branch_id=world.branch_id, month="2026-12")["slips"]  # noqa: E731
                       if x["employee_id"] == hoa.employee_id)
    assert (pay()["paid_days"], pay()["standard_days"], pay()["base_pay_vnd"]) == (2, 26, 400_000)
    with pytest.raises(Forbidden):
        workdays.set_month(s, hoa, branch_id=world.branch_id, month="2026-12", workdays=20)
    for bad in (0, 32):
        with pytest.raises(InvalidRequest):
            workdays.set_month(s, manager, branch_id=world.branch_id, month="2026-12", workdays=bad)
    assert workdays.set_month(s, manager, branch_id=world.branch_id, month="2026-12", workdays=20)["set_by_hand"]
    assert (pay()["standard_days"], pay()["base_pay_vnd"]) == (20, 520_000)
    assert staff_app.my_month(s, hoa, "2026-12")["workdays"] == 20 and staff_app.my_month(s, hoa, "2026-11")["workdays"] == 26
    assert workdays.set_month(s, manager, branch_id=world.branch_id, month="2026-12", workdays=None)["workdays"] == 26
