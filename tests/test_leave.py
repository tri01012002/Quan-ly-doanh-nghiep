from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from spa.errors import Conflict, DomainError, Forbidden, InvalidRequest
from spa.models import Employee, Shift
from spa.services import attendance, bookings, daily_report, leave, shifts
from tests.conftest import vn

DAY = date(2026, 12, 14)


def _shift(w, name, day):
    return shifts.create_shifts(w.session, w.owner, [
        {"employee_id": w.employees[name].id, "start_at": vn(9, day=day), "end_at": vn(17, day=day)}])[0]


def _code(exc) -> str:
    return exc.value.code


def test_allowance_follows_the_labour_code():
    e = Employee(annual_leave_days=12, hired_on=date(2020, 3, 10))
    assert leave.allowance(e, 2024) == 12  # 4 full years
    assert leave.allowance(e, 2025) == 13  # 5 years reached during 2025
    assert leave.allowance(Employee(annual_leave_days=12, hired_on=date(2026, 7, 1)), 2026) == 6  # 6 months
    assert leave.allowance(Employee(annual_leave_days=12, hired_on=date(2027, 1, 5)), 2026) == 0
    assert leave.allowance(Employee(annual_leave_days=14, hired_on=None), 2026) == 14


def test_approval_takes_the_employee_off_the_schedule(world, clock):
    w = world
    hoa = w.employees["Hoa"]
    for day in (15, 16):
        _shift(w, "Hoa", day)
    me = w.ctx_for("technician", hoa)
    manager = w.ctx_for("manager")
    request = leave.create_request(w.session, me, employee_id=None, leave_type="annual",
                                   start_day=date(2026, 12, 15), end_day=date(2026, 12, 16), reason="Về quê")
    assert (request.employee_id, request.days, request.status) == (hoa.id, 2, "pending")
    with pytest.raises(Forbidden):
        leave.approve(w.session, me, request.id)

    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                         service_id=w.facial.id, start_at=vn(10, day=16), employee_id=hoa.id,
                                         idempotency_key=w.key())
    with pytest.raises(Conflict) as exc:
        leave.approve(w.session, manager, request.id)
    assert _code(exc) == "leave_has_bookings"
    assert exc.value.details["bookings"][0]["customer"] == "Khách 1"
    bookings.cancel(w.session, w.owner, booking.id, reason="Khách đổi ngày")

    result = leave.approve(w.session, manager, request.id, note="OK")
    assert result["cancelled_shifts"] == 2 and request.status == "approved"
    hoa_shifts = w.session.query(Shift).filter(Shift.employee_id == hoa.id).all()
    assert {s.status for s in hoa_shifts if s.start_at >= vn(0, day=15)} == {"cancelled"}
    # Nobody can be booked or put on shift on those days any more.
    with pytest.raises(DomainError):
        bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[1].id,
                                service_id=w.facial.id, start_at=vn(10, day=15), employee_id=hoa.id,
                                idempotency_key=w.key())
    with pytest.raises(Conflict) as exc:
        _shift(w, "Hoa", 15)
    assert _code(exc) == "employee_on_leave"

    row = leave.balances(w.session, me, branch_id=w.branch_id, year=2026)
    assert len(row) == 1 and (row[0]["used"], row[0]["remaining"]) == (2, 10)

    # Withdrawn before it starts: the shifts come back.
    result = leave.cancel(w.session, manager, request.id)
    assert result["restored_shifts"] == 2 and request.status == "cancelled"
    assert leave.balances(w.session, me, branch_id=w.branch_id, year=2026)[0]["remaining"] == 12
    _book_again = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[1].id,
                                          service_id=w.facial.id, start_at=vn(10, day=15), employee_id=hoa.id,
                                          idempotency_key=w.key())
    assert _book_again[0].status in ("held", "confirmed")


def test_request_rules(world, clock):
    w = world
    hoa, mai = w.employees["Hoa"], w.employees["Mai"]
    me = w.ctx_for("technician", hoa)
    with pytest.raises(Forbidden):
        leave.create_request(w.session, me, employee_id=mai.id, leave_type="sick",
                             start_day=date(2026, 12, 20), end_day=date(2026, 12, 20))
    with pytest.raises(Conflict) as exc:
        leave.create_request(w.session, me, employee_id=None, leave_type="annual",
                             start_day=date(2027, 1, 4), end_day=date(2027, 1, 16))  # 13 days > 12
    assert _code(exc) == "leave_balance_exceeded" and exc.value.details["remaining"] == 12
    with pytest.raises(InvalidRequest):
        leave.create_request(w.session, me, employee_id=None, leave_type="unpaid",
                             start_day=date(2026, 12, 20), end_day=date(2026, 12, 19))
    with pytest.raises(InvalidRequest):
        leave.create_request(w.session, me, employee_id=None, leave_type="unpaid",
                             start_day=date(2026, 10, 1), end_day=date(2026, 10, 1))  # more than a month back
    first = leave.create_request(w.session, me, employee_id=None, leave_type="annual",
                                 start_day=date(2026, 12, 21), end_day=date(2026, 12, 30))
    with pytest.raises(Conflict) as exc:
        leave.create_request(w.session, me, employee_id=None, leave_type="unpaid",
                             start_day=date(2026, 12, 30), end_day=date(2026, 12, 31))
    assert _code(exc) == "leave_overlap"
    # Pending days count: 10 asked, so only 2 left this year.
    with pytest.raises(Conflict):
        leave.create_request(w.session, me, employee_id=None, leave_type="annual",
                             start_day=date(2026, 12, 18), end_day=date(2026, 12, 20))
    leave.create_request(w.session, me, employee_id=None, leave_type="unpaid",
                         start_day=date(2026, 12, 18), end_day=date(2026, 12, 20))

    # Staff see only their own; managers see the branch. A manager's own leave needs someone else.
    other = leave.create_request(w.session, w.owner, employee_id=mai.id, leave_type="sick",
                                 start_day=date(2026, 12, 15), end_day=date(2026, 12, 15))
    assert {r["employee_name"] for r in leave.list_requests(w.session, me, branch_id=w.branch_id, year=2026)} == {"Hoa"}
    assert len(leave.list_requests(w.session, w.owner, branch_id=w.branch_id, year=2026)) == 3
    assert other.requested_by_user_id == w.owner.user_id
    manager = w.ctx_for("manager", w.employees["Tuấn"])
    own = leave.create_request(w.session, manager, employee_id=None, leave_type="personal",
                               start_day=date(2026, 12, 24), end_day=date(2026, 12, 26), reason="Đám cưới")
    with pytest.raises(Forbidden) as exc:
        leave.approve(w.session, manager, own.id)
    assert _code(exc) == "own_leave"
    leave.approve(w.session, w.owner, own.id)

    # The employee may withdraw a pending request, not an approved one.
    leave.cancel(w.session, me, first.id)
    assert first.status == "cancelled"
    leave.reject(w.session, manager, other.id, note="Thiếu người")
    with pytest.raises(Conflict):
        leave.approve(w.session, manager, other.id)


def test_sick_day_recorded_after_the_fact_is_not_an_absence(world, clock):
    w = world
    clock.set(vn(9, 2))
    attendance.check_in(w.session, w.owner, employee_id=w.employees["Hoa"].id, method="manual")
    clock.set(vn(18))
    sick = leave.create_request(w.session, w.owner, employee_id=w.employees["Tuấn"].id, leave_type="sick",
                                start_day=DAY, end_day=DAY, reason="Sốt")
    assert leave.approve(w.session, w.owner, sick.id)["cancelled_shifts"] == 1
    rows = {r["full_name"]: r for r in attendance.summary(w.session, w.owner, branch_id=w.branch_id,
                                                         start_day=DAY, end_day=DAY)}
    assert (rows["Tuấn"]["absent_shifts"], rows["Tuấn"]["leave_days"]) == (0, 1)
    assert rows["Lan"]["absent_shifts"] == 1
    # Hoa clocked in today: a leave for today would hide a day she worked.
    worked = leave.create_request(w.session, w.owner, employee_id=w.employees["Hoa"].id, leave_type="sick",
                                  start_day=DAY, end_day=DAY)
    with pytest.raises(Conflict) as exc:
        leave.approve(w.session, w.owner, worked.id)
    assert _code(exc) == "leave_day_attended" and exc.value.details["days"] == ["2026-12-14"]


def test_daily_report_mentions_leave(world, clock):
    w = world
    _shift(w, "Mai", 15)
    away = leave.create_request(w.session, w.owner, employee_id=w.employees["Mai"].id, leave_type="annual",
                                start_day=date(2026, 12, 15), end_day=date(2026, 12, 15))
    leave.approve(w.session, w.owner, away.id)
    leave.create_request(w.session, w.owner, employee_id=w.employees["Hoa"].id, leave_type="annual",
                         start_day=date(2026, 12, 28), end_day=date(2026, 12, 29))
    facts = daily_report.build_facts(w.session, w.org_id, DAY)
    b = facts["branches"][0]
    assert (b["tomorrow_on_leave"], b["leave_pending"]) == (["Mai"], 1)
    text = daily_report.figures_text(facts)
    assert "Ngày mai nghỉ phép: Mai" in text and "1 đơn nghỉ phép chờ duyệt" in text


def test_leave_over_http(world, clock):
    from tests.test_api import API, auth, login

    w = world
    w.ctx_for("technician", w.employees["Hoa"])  # user{n}@spa.test, Spa-test-pass-26
    email = f"user{w._seq}@spa.test"
    with TestClient(__import__("spa.main", fromlist=["create_app"]).create_app()) as client:
        staff = auth(login(client, email))
        owner = auth(login(client, "owner@spa.test"))
        res = client.post(f"{API}/leave/requests", headers=staff,
                          json={"leave_type": "annual", "start_day": "2026-12-22", "end_day": "2026-12-23"})
        assert res.status_code == 201, res.text
        request = res.json()
        assert request["employee_name"] == "Hoa" and request["requested_by_self"] is True
        assert client.post(f"{API}/leave/requests/{request['id']}/approve", headers=staff, json={}).status_code == 403
        res = client.post(f"{API}/leave/requests/{request['id']}/approve", headers=owner, json={"note": "OK"})
        assert res.status_code == 200 and res.json()["status"] == "approved"
        mine = client.get(f"{API}/leave/balances", headers=staff,
                          params={"branch_id": w.branch_id, "year": 2026}).json()
        assert [(r["full_name"], r["used"]) for r in mine] == [("Hoa", 2)]
        everyone = client.get(f"{API}/leave/balances", headers=owner,
                              params={"branch_id": w.branch_id, "year": 2026}).json()
        assert len(everyone) == 4
        bad = client.post(f"{API}/leave/requests", headers=staff,
                          json={"leave_type": "holiday", "start_day": "2026-12-22", "end_day": "2026-12-22"})
        assert bad.status_code == 422
