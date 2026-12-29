"""Attendance by the company Wi-Fi: clear days enter by themselves, the others go employee -> manager."""

from __future__ import annotations

from datetime import date, datetime, time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from spa.config import settings
from spa.db import get_session
from spa.errors import Conflict, Forbidden, InvalidRequest, Unauthorized
from spa.main import app
from spa.models import Attendance, Shift, StaffNotification, WifiDay, WifiPhone
from spa.security import issue_token
from spa.services import timesheet, wifi_attendance as wifi
from tests.conftest import vn

D = date(2026, 12, 15)


@pytest.fixture
def w(world, clock, monkeypatch):
    monkeypatch.setattr(settings, "ATTENDANCE_GRACE_MINUTES", 1)
    w = world
    w.session.query(Shift).delete()
    clock.set(vn(7, 50, 15))
    w.wkey = wifi.create_site(w.session, w.owner, branch_id=w.branch_id, url="http://192.168.1.241:8015/")
    w.site = wifi.site_by_key(w.session, w.wkey)
    w.hoa, w.mai = w.ctx_for("technician", w.employees["Hoa"]), w.ctx_for("technician", w.employees["Mai"])
    w.boss = w.ctx_for("manager", w.employees["Lan"])
    w.phone = {n: _link(w, c) for n, c in (("Hoa", w.hoa), ("Mai", w.mai), ("Lan", w.boss))}
    w.session.query(WifiDay).delete()
    w.session.commit()
    return w


def _token(w, ctx, purpose):
    return wifi.start(w.session, ctx, branch_id=w.branch_id, purpose=purpose, consent=True)["url"].split("?ma=")[1]


def _link(w, ctx, phone_id=None):
    return wifi.link(w.session, w.site, token=_token(w, ctx, "link"), phone_id=phone_id)


def _seen(w, name, came, went, gap=0, day=D):
    t = [datetime.combine(day, time.fromisoformat(x)) for x in (came, went)]
    return wifi.report(w.session, w.site, [{"phone_id": w.phone[name], "day": day, "first": t[0], "last": t[1], "gap": gap}])


def _day(w, name, day=D):
    w.session.expire_all()
    return w.session.execute(select(WifiDay).where(WifiDay.employee_id == w.employees[name].id, WifiDay.day == day)).scalar_one()


def _units(w, name):
    from spa.models import Branch
    e = w.employees[name]
    return timesheet.totals(timesheet.days(w.session, w.org_id, w.session.get(Branch, w.branch_id), D, D, [e])[e.id])["worked_units"]


def test_a_clear_day_enters_by_itself_only_when_it_is_over(w, clock):
    clock.set(vn(18, 0, 15))
    _seen(w, "Hoa", "08:01", "17:30")
    assert _day(w, "Hoa").status == "open" and _units(w, "Hoa") == 0
    clock.set(vn(7, 0, 16))
    _seen(w, "Hoa", "08:01", "17:35")
    row = _day(w, "Hoa")
    assert row.status == "auto" and _units(w, "Hoa") == 1
    record = w.session.get(Attendance, row.attendance_id)
    assert (record.check_in_at, record.check_out_at, record.late_minutes, record.method) == (vn(8, 1, 15), vn(17, 35, 15), 0, "device")
    _seen(w, "Hoa", "07:00", "19:00")  # sent again: nothing changes, nothing twice
    assert _day(w, "Hoa").last_seen_at == vn(17, 35, 15)
    assert len(w.session.execute(select(Attendance)).scalars().all()) == 1


@pytest.mark.parametrize("came,went,gap,code", [
    ("08:02", "17:30", 0, "late"), ("08:00", "17:20", 0, "early"), ("08:00", "17:30", 61, "gap"),
    ("08:00", "12:00", 0, "half"), ("13:30", "17:30", 0, "half"), ("08:00", "08:00", 0, "once")])
def test_a_doubtful_day_waits_and_tells_its_employee(w, clock, came, went, gap, code):
    clock.set(vn(7, 0, 16))
    _seen(w, "Hoa", came, went, gap)
    assert _day(w, "Hoa").status == "check" and _units(w, "Hoa") == 0
    assert [i["code"] for i in wifi.mine(w.session, w.hoa)["days"][0]["issues"]] == [code]
    told = w.session.execute(select(StaffNotification).where(StaffNotification.link == "wifi-attendance")).scalars().all()
    assert [n.user_id for n in told] == [w.hoa.user_id]


def test_employee_explains_and_the_manager_approves_the_batch(w, clock):
    clock.set(vn(7, 0, 16))
    _seen(w, "Hoa", "10:51", "16:23", 96)
    _seen(w, "Mai", "08:30", "17:30")
    _seen(w, "Lan", "09:00", "17:30")
    wifi.explain(w.session, w.hoa, day=D, check_in=time(7, 55), check_out=time(17, 35), reason="Máy ngủ")
    wifi.explain(w.session, w.boss, day=D, check_in=time(8), check_out=time(17, 35), reason="Quên máy")
    listed = {r["full_name"]: r for r in wifi.staff(w.session, w.boss, branch_id=w.branch_id, day=D)["waiting"]}
    names = lambda: [p["full_name"] for p in wifi.staff(w.session, w.boss, branch_id=w.branch_id, day=D)["people"]]
    assert names() == ["Hoa", "Lan", "Mai"]  # Tuấn has no account
    from spa.services import setup
    setup.update_staff_account(w.session, w.owner, w.mai.user_id, active=False)
    assert names() == ["Hoa", "Lan"]
    assert listed["Lan"]["own"] and not listed["Hoa"]["own"] and listed["Mai"]["status"] == "check"
    result = wifi.approve_many(w.session, w.boss, [_day(w, n).id for n in ("Hoa", "Mai", "Lan")])
    assert result["approved"] == 1 and sorted(f["code"] for f in result["failed"]) == ["own_attendance", "wifi_not_sent"]
    assert (_units(w, "Hoa"), _units(w, "Mai"), _units(w, "Lan")) == (1, 0, 0)
    record = w.session.get(Attendance, _day(w, "Hoa").attendance_id)
    assert (record.check_in_at, record.method, record.late_minutes) == (vn(7, 55, 15), "manual", 0)
    assert wifi.approve_many(w.session, w.owner, [_day(w, "Lan").id])["approved"] == 1
    with pytest.raises(Conflict):
        wifi.explain(w.session, w.hoa, day=D, check_in=time(7), check_out=time(18), reason="Đổi ý")


def test_manager_corrects_refuses_and_reopens(w, clock):
    clock.set(vn(7, 0, 16))
    _seen(w, "Hoa", "08:30", "17:30")
    _seen(w, "Mai", "08:00", "12:02")
    one = wifi.decide(w.session, w.boss, _day(w, "Hoa").id, action="approve", check_in=time(8, 10), check_out=time(17, 30))
    assert one["units"] == 1 and w.session.execute(select(Attendance.late_minutes)).scalar_one() == 10
    assert wifi.decide(w.session, w.boss, _day(w, "Mai").id, action="approve")["units"] == 0.5 and _units(w, "Mai") == 0.5
    with pytest.raises(InvalidRequest):
        wifi.decide(w.session, w.boss, _day(w, "Hoa").id, action="reopen")
    wifi.decide(w.session, w.boss, _day(w, "Hoa").id, action="reopen", note="Sai ngày")
    assert _day(w, "Hoa").status == "check" and _units(w, "Hoa") == 0
    wifi.decide(w.session, w.boss, _day(w, "Hoa").id, action="reject", note="Không đi làm")
    _seen(w, "Hoa", "08:00", "17:30")
    assert _day(w, "Hoa").status == "rejected" and _units(w, "Hoa") == 0


def test_a_forgotten_wifi_day_can_be_asked_for(w, clock):
    clock.set(vn(7, 0, 16))
    for day, came, went in ((date(2026, 12, 16), 6, 7), (date(2026, 12, 1), 8, 17), (D, 17, 8)):
        with pytest.raises(InvalidRequest):
            wifi.explain(w.session, w.hoa, day=day, check_in=time(came), check_out=time(went), reason="Quên Wi-Fi")
    out = wifi.explain(w.session, w.hoa, day=D, check_in=time(8), check_out=time(17, 30), reason="Quên Wi-Fi")
    assert [i["code"] for i in out["issues"]] == ["unseen"] and out["status"] == "sent"
    wifi.approve_many(w.session, w.boss, [out["id"]])
    assert _units(w, "Hoa") == 1


def test_a_planned_half_day_and_a_shift_are_judged_by_the_plan(w, clock):
    from spa.services import shifts
    clock.set(vn(7, 0, 14))
    shifts.create_shifts(w.session, w.owner, [
        {"employee_id": w.employees["Hoa"].id, "start_at": vn(13, 30, 15), "end_at": vn(17, 30, 15)},
        {"employee_id": w.employees["Mai"].id, "start_at": vn(9, 0, 15), "end_at": vn(17, 0, 15)}])
    clock.set(vn(7, 0, 16))
    _seen(w, "Hoa", "13:25", "17:31")
    _seen(w, "Mai", "08:58", "17:00")
    assert (_day(w, "Hoa").status, _units(w, "Hoa"), _day(w, "Mai").status, _units(w, "Mai")) == ("auto", 0.5, "auto", 1)


def test_here_button_works_once_registered_and_marks_a_strange_phone(w, clock):
    clock.set(vn(7, 58, 15))
    wifi.here(w.session, w.site, token=_token(w, w.hoa, "here"), phone_id=w.phone["Hoa"])
    clock.set(vn(17, 31, 15))
    wifi.here(w.session, w.site, token=_token(w, w.hoa, "here"), phone_id=w.phone["Hoa"])
    wifi.here(w.session, w.site, token=_token(w, w.mai, "here"), phone_id=None)
    with pytest.raises(Conflict):  # one phone does not speak for two people
        wifi.here(w.session, w.site, token=_token(w, w.mai, "here"), phone_id=w.phone["Hoa"])
    with pytest.raises(Conflict):
        _link(w, w.mai, w.phone["Hoa"])
    clock.set(vn(7, 0, 16))
    wifi.report(w.session, w.site, [])
    assert _day(w, "Hoa").status == "auto" and _day(w, "Mai").status == "check" and _day(w, "Mai").other_phone


def test_tokens_and_keys_are_for_one_use_only(w, clock):
    here = _token(w, w.hoa, "here")
    for bad in ("x", issue_token(w.hoa.user_id), here):
        with pytest.raises(Unauthorized):
            wifi.link(w.session, w.site, token=bad, phone_id=None)
    for key in (None, "", "sai"):
        with pytest.raises(Unauthorized):
            wifi.site_by_key(w.session, key)
    new = wifi.create_site(w.session, w.owner, branch_id=w.branch_id, url="http://x")  # a new key ends the old one
    assert wifi.site_by_key(w.session, new)
    with pytest.raises(Unauthorized):
        wifi.site_by_key(w.session, w.wkey)
    with pytest.raises(InvalidRequest):
        wifi.start(w.session, w.hoa, branch_id=w.branch_id, purpose="link", consent=False)
    with pytest.raises(Forbidden):
        wifi.create_site(w.session, w.boss, branch_id=w.branch_id, url="http://x")


def test_unlink_makes_the_scanner_forget_and_bad_reports_are_ignored(w, clock):
    clock.set(vn(18, 0, 15))
    assert w.phone["Hoa"] in _seen(w, "Hoa", "08:00", "17:00")["phones"]
    wifi.unlink(w.session, w.hoa, w.branch_id)
    assert w.phone["Hoa"] not in _seen(w, "Hoa", "07:00", "17:50")["phones"]
    assert _day(w, "Hoa").first_seen_at == vn(8, 0, 15) and len(w.session.execute(select(WifiPhone)).all()) == 2
    _seen(w, "Mai", "08:00", "23:00")                       # ahead of now
    _seen(w, "Mai", "08:00", "17:00", day=date(2026, 11, 1))  # too old
    assert w.session.execute(select(WifiDay).where(WifiDay.employee_id == w.employees["Mai"].id)).first() is None


def test_who_may_do_what_over_http(w, clock, engine):
    app.dependency_overrides[get_session] = lambda: w.session
    try:
        c = TestClient(app)
        clock.set(vn(7, 0, 16))
        _seen(w, "Hoa", "08:30", "17:30")
        day_id = _day(w, "Hoa").id
        clock_token = {n: {"Authorization": "Bearer " + issue_token(x.user_id)} for n, x in (("hoa", w.hoa), ("boss", w.boss), ("mai", w.mai))}
        clock.set(vn(7, 0, 16))
        get = lambda who, path: c.get("/api/v1" + path, headers=clock_token[who]).status_code
        assert get("hoa", "/wifi-attendance/me") == 200 and get("boss", f"/wifi-attendance/staff?branch_id={w.branch_id}&day={D}") == 200
        assert get("hoa", f"/wifi-attendance/staff?branch_id={w.branch_id}&day={D}") == 403
        for who in ("hoa", "mai"):
            assert c.post(f"/api/v1/wifi-attendance/days/{day_id}", json={"action": "approve"}, headers=clock_token[who]).status_code == 403
            assert c.post("/api/v1/wifi-attendance/approve", json={"ids": [day_id]}, headers=clock_token[who]).status_code == 403
        assert c.post("/api/v1/wifi-scanner/report", json={"seen": []}, headers=clock_token["boss"]).status_code == 401
        assert c.post("/api/v1/wifi-scanner/report", json={"seen": []}, headers={"X-Wifi-Key": w.wkey}).status_code == 200
        link = c.post("/api/v1/wifi-attendance/me/start", json={"branch_id": w.branch_id, "purpose": "here"}, headers=clock_token["hoa"]).json()["url"]
        assert link.startswith("http://192.168.1.241:8015/co-mat?ma=")
        assert c.get("/api/v1/wifi-attendance/me", headers={"Authorization": "Bearer " + link.split("ma=")[1]}).status_code == 401
    finally:
        app.dependency_overrides.pop(get_session, None)
