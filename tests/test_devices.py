"""Time clocks: pairing punches into attendance, mapping user numbers, the USB file, the ZKTeco push protocol."""

from __future__ import annotations

from collections import Counter

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.models import Attendance, ConfigChange, DevicePunch
from spa.services import attendance, devices
from tests.conftest import vn


def _device(w, **kw):
    return devices.create_device(w.session, w.owner, branch_id=w.branch_id, serial_number=kw.pop("serial", "cqz7230"),
                                 display_name="Máy cửa chính", **kw)


def _push(w, device, *lines, stamp=None):
    return devices.receive(w.session, device, table="ATTLOG", stamp=stamp, body="\n".join(lines))


def _records(w, name):
    return w.session.execute(
        select(Attendance).where(Attendance.employee_id == w.employees[name].id).order_by(Attendance.check_in_at)
    ).scalars().all()


def test_punches_pair_into_attendance(world, clock):
    w = world
    device = _device(w)
    assert device.serial_number == "CQZ7230"
    devices.set_user(w.session, w.owner, device.id, pin="1", employee_id=w.employees["Hoa"].id)
    devices.set_user(w.session, w.owner, device.id, pin="0002", employee_id=w.employees["Mai"].id)  # stored as "2"
    clock.set(vn(18))
    body = [
        "1\t2026-12-14 09:07:00\t0\t1\t0\t0",     # Hoa in, 7 minutes late
        "1\t2026-12-14 09:08:10\t0\t1\t0\t0",     # pressed again: duplicate
        "1\t2026-12-14 16:30:00\t0\t1\t0\t0",     # Hoa out, 30 minutes early (the in/out key is ignored)
        "   00002\t2026-12-14 08:55\t255\t15",   # Mai in, padded PIN, no seconds, face
        "3\t2026-12-14 09:00:00\t0\t1",           # nobody has PIN 3 yet
        "not a punch",
        "1\t2026-12-14 19:00:00\t0\t1",           # an hour ahead of now: wrong device clock
        "1\t2026-10-01 09:00:00\t0\t1",           # long before the device was registered
    ]
    counts = _push(w, device, *body, stamp="123")
    assert counts == {"check_in": 2, "check_out": 1, "duplicate": 1, "unmapped": 1, "clock_ahead": 1,
                      "too_old": 1, "unreadable": 1}
    assert device.attlog_stamp == "123"
    # The device sends the same lines again (no OK received): nothing changes.
    assert _push(w, device, *body) == {"already_received": 6, "too_old": 1, "unreadable": 1}

    [hoa] = _records(w, "Hoa")
    assert (hoa.method, hoa.late_minutes, hoa.early_leave_minutes, hoa.check_out_at) == ("device", 7, 30, vn(16, 30))
    assert hoa.shift_id is not None
    [mai] = _records(w, "Mai")
    assert mai.check_out_at is None and mai.late_minutes == 0

    # Linking PIN 3 applies the punch that was waiting.
    users = devices.list_users(w.session, w.owner, device.id)
    assert [u["pin"] for u in users["unmapped"]] == ["3"] and users["unmapped"][0]["punches"] == 1
    devices.set_user(w.session, w.owner, device.id, pin="3", employee_id=w.employees["Tuấn"].id)
    [tuan] = _records(w, "Tuấn")
    assert tuan.check_in_at == vn(9) and tuan.method == "device"
    assert devices.list_users(w.session, w.owner, device.id)["unmapped"] == []

    # A late upload inside a recorded stretch, or older than a check-in already made, changes nothing.
    devices.set_user(w.session, w.owner, device.id, pin="4", employee_id=w.employees["Lan"].id)
    attendance.check_in(w.session, w.owner, employee_id=w.employees["Lan"].id, method="manual", at=vn(9, 30))
    assert _push(w, device, "4\t2026-12-14 09:10:00", "1\t2026-12-14 12:00:00") == {"out_of_order": 1, "overlap": 1}
    assert len(_records(w, "Lan")) == 1 and len(_records(w, "Hoa")) == 1

    # Mai forgot to check out. Her punch the next morning starts a new day instead of closing a 24-hour one.
    clock.set(vn(10, day=15))
    assert _push(w, device, "2\t2026-12-15 09:00:00") == {"check_in": 1}
    first, second = _records(w, "Mai")
    assert first.check_out_at is None and second.check_in_at == vn(9, day=15)
    # ...and a manager's check-out applies to today's record, not yesterday's.
    clock.set(vn(18, day=15))
    attendance.check_out(w.session, w.owner, employee_id=w.employees["Mai"].id, method="manual")
    w.session.refresh(first)
    assert first.check_out_at is None and _records(w, "Mai")[1].check_out_at == vn(18, day=15)
    row = next(r for r in attendance.summary(w.session, w.owner, branch_id=w.branch_id, start_day=vn(0).date(),
                                             end_day=vn(0).date()) if r["full_name"] == "Mai")
    assert row["missing_checkout"] == 1

    punches = devices.list_punches(w.session, w.owner, branch_id=w.branch_id, day=vn(0).date())
    assert Counter(p["result"] for p in punches) == Counter({"check_in": 3, "check_out": 1, "duplicate": 1,
                                                             "clock_ahead": 1, "out_of_order": 1, "overlap": 1})
    assert {p["employee_name"] for p in punches if p["result"] == "check_in"} == {"Hoa", "Mai", "Tuấn"}


def test_settings_are_the_owners_and_the_file_is_the_managers(world, clock):
    w = world
    manager = w.ctx_for("manager")
    with pytest.raises(Forbidden) as refused:
        devices.create_device(w.session, manager, branch_id=w.branch_id, serial_number="ABC12345", display_name="X")
    assert refused.value.code == "settings_owner_only"
    device = _device(w, allowed_ips=" 203.0.113.7,  10.0.0.0/24 ")
    assert device.allowed_ips == "203.0.113.7, 10.0.0.0/24"
    with pytest.raises(Conflict) as twice:
        _device(w)
    assert twice.value.code == "device_exists"
    for bad in ({"serial": "a b"}, {"serial": "OTHER123", "allowed_ips": "không phải ip"}):
        with pytest.raises(InvalidRequest):
            _device(w, **bad)
    with pytest.raises(Forbidden):
        devices.set_user(w.session, manager, device.id, pin="1", employee_id=w.employees["Hoa"].id)
    with pytest.raises(InvalidRequest) as bad_pin:
        devices.set_user(w.session, w.owner, device.id, pin="1 2", employee_id=w.employees["Hoa"].id)
    assert bad_pin.value.code == "invalid_pin"
    devices.set_user(w.session, w.owner, device.id, pin="1", employee_id=w.employees["Hoa"].id)
    assert [d.id for d in devices.list_devices(w.session, manager)] == [device.id]

    # The device can't reach the server: a manager uploads the attlog file copied off it with a USB stick.
    clock.set(vn(18))
    attlog = b"        1\t2026-12-14 08:58:41\t0\t1\t0\t0\r\n        1\t2026-12-14 17:02:13\t1\t1\t0\t0\r\n"
    result = devices.import_file(w.session, manager, device.id, attlog)
    assert result == {"lines": 2, "unreadable": 0, "results": {"check_in": 1, "check_out": 1}}
    [record] = _records(w, "Hoa")
    assert (record.late_minutes, record.early_leave_minutes) == (0, 0)
    assert w.session.execute(select(DevicePunch.source)).scalars().all() == ["file", "file"]
    with pytest.raises(InvalidRequest) as empty:
        devices.import_file(w.session, manager, device.id, b"hello")
    assert empty.value.code == "no_punches"
    with pytest.raises(Forbidden):
        devices.import_file(w.session, w.ctx_for("receptionist"), device.id, attlog)

    # Settings changes are logged; the device's own contact (last seen, rejected calls) is not.
    devices.update_device(w.session, w.owner, device.id, allowed_ips="")
    devices.seen(w.session, device, "203.0.113.7", allowed=True)
    devices.seen(w.session, device, "198.51.100.1", allowed=False)
    logged = w.session.execute(
        select(ConfigChange.entity_type, ConfigChange.action).where(ConfigChange.entity_type.like("attendance_device%"))
    ).all()
    assert Counter(logged) == Counter({("attendance_device", "create"): 1, ("attendance_device", "update"): 1,
                                       ("attendance_device_user", "create"): 1})
    assert (device.rejected_count, device.last_rejected_ip, device.last_seen_ip) == (1, "198.51.100.1", "203.0.113.7")


def test_zkteco_push_over_http(world, clock):
    from tests.test_api import API, auth, login

    w = world
    device = _device(w)
    devices.set_user(w.session, w.owner, device.id, pin="1", employee_id=w.employees["Hoa"].id)
    clock.set(vn(9, 3))
    sn = {"SN": "CQZ7230"}
    with TestClient(__import__("spa.main", fromlist=["create_app"]).create_app()) as client:
        hello = client.get("/iclock/cdata", params={**sn, "options": "all", "pushver": "2.4.1"})
        assert hello.status_code == 200 and hello.headers["content-type"].startswith("text/plain")
        assert "GET OPTION FROM: CQZ7230" in hello.text and "TimeZone=7" in hello.text
        assert "ATTLOGStamp=None" in hello.text and "Realtime=1" in hello.text
        assert client.get("/iclock/cdata", params={"SN": "NOPE0000", "options": "all"}).status_code == 404

        res = client.post("/iclock/cdata", params={**sn, "table": "ATTLOG", "Stamp": "9"},
                          content="1\t2026-12-14 09:02:55\t0\t1\t0\t0\n")
        assert (res.status_code, res.text) == (200, "OK")
        assert client.post("/iclock/cdata", params={**sn, "table": "OPERLOG"}, content="USER PIN=1\tName=Hoa").text == "OK"
        assert client.get("/iclock/getrequest", params=sn).text == "OK"
        assert client.post("/iclock/devicecmd", params=sn, content="ID=1&Return=0").text == "OK"
        assert "ATTLOGStamp=9" in client.get("/iclock/cdata", params={**sn, "options": "all"}).text
        [record] = _records(w, "Hoa")
        assert record.method == "device" and record.late_minutes == 0

        owner = auth(login(client, "owner@spa.test"))
        listed = client.get(f"{API}/attendance-devices", headers=owner).json()
        assert listed[0]["last_seen_at"] is not None
        status = client.get(f"{API}/attendance/devices-status", headers=owner).json()["devices"][0]
        assert (status["quiet"], status["unmapped_punches"]) == (False, 0)
        # Nobody claims a device punch through the app.
        res = client.post(f"{API}/attendance/check-in", headers=owner, json={"method": "device"})
        assert res.status_code == 422
        res = client.post(f"{API}/attendance-devices/{device.id}/import", headers=owner,
                          content=b"1\t2026-12-14 09:02:55\t0\t1\n")
        assert res.json()["results"] == {"already_received": 1}

        # Only from the spa's own internet address, once set; a turned-off device is unknown.
        assert client.patch(f"{API}/attendance-devices/{device.id}", headers=owner,
                            json={"allowed_ips": "203.0.113.7"}).status_code == 200
        assert client.get("/iclock/getrequest", params=sn).status_code == 403
        client.patch(f"{API}/attendance-devices/{device.id}", headers=owner, json={"allowed_ips": "", "is_active": False})
        assert client.get("/iclock/getrequest", params=sn).status_code == 404
    w.session.expire_all()
    assert device.rejected_count == 1
