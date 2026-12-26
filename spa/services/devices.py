"""Time clocks: register devices, link the user numbers (PIN) enrolled on them to employees, and turn their
punches into attendance.

Punches arrive two ways, in the same line format:
- **push** (ZKTeco "ADMS" / cloud server): the device calls ``/iclock/cdata`` itself every few seconds;
- **file**: the ``<SN>_attlog.dat`` a manager copies off the device with a USB stick and uploads.

Pairing ignores the device's in/out key: many devices have none and send 0 or 255 for everything. The
first punch opens a check-in, the next one within ``attendance.MAX_SESSION`` closes it. Every punch is kept
with what became of it (``DevicePunch.result``), so a manager can see why a punch changed nothing.
"""

from __future__ import annotations

import ipaddress
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.db import new_id
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import Attendance, AttendanceDevice, Branch, DevicePunch, DeviceUser, Employee
from spa.services import attendance, permissions
from spa.tenancy import TenantContext, load_branch

SERIAL = re.compile(r"^[A-Za-z0-9_-]{4,64}$")
PIN = re.compile(r"^[A-Za-z0-9]{1,32}$")
# "  12\t2026-12-10 08:01:02\t0\t1\t0\t0": PIN, local time, status, verify, then fields we don't use.
LINE = re.compile(r"^\s*([A-Za-z0-9]{1,32})\s+(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}(?::\d{2})?)(?:\s+(\d+))?(?:\s+(\d+))?")
# Two punches this close are one person pressing twice (or the device sending twice).
DUPLICATE_WINDOW = timedelta(minutes=2)
# A punch stamped further ahead than this means the device clock is wrong.
CLOCK_AHEAD = timedelta(minutes=5)
# On first connection a device uploads its whole memory: only this much before it was registered is used.
BACKFILL = timedelta(days=31)
MAX_FILE_BYTES = 5 * 1024 * 1024


def normalize_pin(pin: str) -> str:
    """Devices pad numeric PINs differently ("0012" in a file, "12" when pushed): compare them as numbers."""
    pin = pin.strip()
    return (pin.lstrip("0") or "0") if pin.isdigit() else pin.upper()


# --------------------------------------------------------------------------- devices


def device_out(device: AttendanceDevice) -> dict:
    return {
        "id": device.id, "branch_id": device.branch_id, "serial_number": device.serial_number,
        "display_name": device.display_name, "allowed_ips": device.allowed_ips, "is_active": device.is_active,
        "last_seen_at": device.last_seen_at, "last_seen_ip": device.last_seen_ip,
        "rejected_count": device.rejected_count, "last_rejected_ip": device.last_rejected_ip,
        "created_at": device.created_at,
    }


def _check_ips(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    parts = [p.strip() for p in re.split(r"[,\s]+", value) if p.strip()]
    for part in parts:
        try:
            ipaddress.ip_network(part, strict=False)
        except ValueError as exc:
            raise InvalidRequest(f"Not an IP address or range: {part}", code="invalid_ip") from exc
    return ", ".join(parts)


def get_device(session: Session, ctx: TenantContext, device_id: str) -> AttendanceDevice:
    device = session.get(AttendanceDevice, device_id)
    if device is None or device.organization_id != ctx.organization_id:
        raise NotFound("Time clock not found")
    ctx.check_branch(device.branch_id)
    return device


def list_devices(session: Session, ctx: TenantContext) -> list[AttendanceDevice]:
    ctx = permissions.require(session, ctx, "attendance.view")
    query = select(AttendanceDevice).where(AttendanceDevice.organization_id == ctx.organization_id)
    query = query.where(ctx.only(AttendanceDevice.branch_id))
    return list(session.execute(query.order_by(AttendanceDevice.created_at)).scalars())


def create_device(session: Session, ctx: TenantContext, *, branch_id: str, serial_number: str, display_name: str,
                  allowed_ips: str | None = None) -> AttendanceDevice:
    ctx = permissions.require(session, ctx, "attendance.configure")
    load_branch(session, ctx, branch_id)
    serial_number = serial_number.strip().upper()
    if not SERIAL.match(serial_number):
        raise InvalidRequest("The serial number is letters and digits, as shown on the device", code="invalid_serial")
    if session.execute(select(AttendanceDevice.id).where(AttendanceDevice.serial_number == serial_number)).first():
        raise Conflict("This time clock is already registered", code="device_exists")
    device = AttendanceDevice(organization_id=ctx.organization_id, branch_id=branch_id, serial_number=serial_number,
                              display_name=display_name.strip(), allowed_ips=_check_ips(allowed_ips))
    session.add(device)
    session.commit()
    return device


def update_device(session: Session, ctx: TenantContext, device_id: str, **fields) -> AttendanceDevice:
    ctx = permissions.require(session, ctx, "attendance.configure")
    device = get_device(session, ctx, device_id)
    if "display_name" in fields and fields["display_name"] is not None:
        device.display_name = fields["display_name"].strip()
    if "allowed_ips" in fields:
        device.allowed_ips = _check_ips(fields["allowed_ips"])
    if "is_active" in fields and fields["is_active"] is not None:
        device.is_active = fields["is_active"]
    session.commit()
    return device


# --------------------------------------------------------------------------- PIN → employee


def list_users(session: Session, ctx: TenantContext, device_id: str) -> dict:
    ctx = permissions.require(session, ctx, "attendance.view")
    device = get_device(session, ctx, device_id)
    rows = session.execute(
        select(DeviceUser, Employee).join(Employee, Employee.id == DeviceUser.employee_id)
        .where(DeviceUser.device_id == device.id)
    ).all()
    users = sorted(({"id": u.id, "pin": u.pin, "employee_id": e.id, "employee_name": e.full_name} for u, e in rows),
                   key=lambda u: (len(u["pin"]), u["pin"]))
    # PINs seen in punches that nobody is linked to: what the owner needs to map.
    unmapped = session.execute(
        select(DevicePunch.pin, func.count(), func.max(DevicePunch.punched_at))
        .where(DevicePunch.device_id == device.id, DevicePunch.result == "unmapped")
        .group_by(DevicePunch.pin)
    ).all()
    return {"users": users, "unmapped": [{"pin": p, "punches": n, "last_punch_at": last}
                                         for p, n, last in sorted(unmapped, key=lambda r: (len(r[0]), r[0]))]}


def set_user(session: Session, ctx: TenantContext, device_id: str, *, pin: str, employee_id: str) -> DeviceUser:
    """Link a PIN to an employee. Punches already received for that PIN and not yet linked are applied now."""
    ctx = permissions.require(session, ctx, "attendance.configure")
    device = get_device(session, ctx, device_id)
    if not PIN.match(pin.strip()):
        raise InvalidRequest("The user number on the device is letters and digits", code="invalid_pin")
    pin = normalize_pin(pin)
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id:
        raise NotFound("Employee not found")
    ctx.check_branch(employee.branch_id)
    user = session.execute(
        select(DeviceUser).where(DeviceUser.device_id == device.id, DeviceUser.pin == pin)
    ).scalar_one_or_none()
    if user is None:
        user = DeviceUser(organization_id=ctx.organization_id, device_id=device.id, pin=pin, employee_id=employee.id)
        session.add(user)
    else:
        user.employee_id = employee.id  # punches already applied stay with whoever had the PIN then
    waiting = session.execute(
        select(DevicePunch).where(DevicePunch.device_id == device.id, DevicePunch.pin == pin,
                                  DevicePunch.result == "unmapped").order_by(DevicePunch.punched_at)
    ).scalars().all()
    for punch in waiting:
        _apply(session, punch, employee)
    session.commit()
    return user


def delete_user(session: Session, ctx: TenantContext, user_id: str) -> None:
    ctx = permissions.require(session, ctx, "attendance.configure")
    user = session.get(DeviceUser, user_id)
    if user is None or user.organization_id != ctx.organization_id:
        raise NotFound("Device user not found")
    get_device(session, ctx, user.device_id)
    session.delete(user)
    session.commit()


# --------------------------------------------------------------------------- punches


@dataclass(frozen=True)
class Punch:
    pin: str
    local_time: datetime  # naive: the device's wall clock
    status_code: int | None = None
    verify_code: int | None = None


def parse_lines(text: str) -> tuple[list[Punch], int]:
    """ATTLOG lines (push body or attlog.dat) → punches, and how many lines could not be read."""
    punches, bad = [], 0
    for line in text.splitlines():
        if not line.strip():
            continue
        match = LINE.match(line)
        if not match:
            bad += 1
            continue
        pin, day, clock, status, verify = match.groups()
        try:
            when = datetime.fromisoformat(f"{day} {clock if clock.count(':') == 2 else clock + ':00'}")
        except ValueError:
            bad += 1
            continue
        punches.append(Punch(pin=normalize_pin(pin), local_time=when,
                             status_code=int(status) if status else None, verify_code=int(verify) if verify else None))
    return punches, bad


def _apply(session: Session, punch: DevicePunch, employee: Employee | None) -> None:
    """Decide what the punch means for the employee's attendance (see PUNCH_RESULTS)."""
    punch.employee_id = employee.id if employee else None
    if employee is None:
        punch.result = "unmapped"
        return
    if not employee.is_active:
        punch.result = "inactive"
        return
    at = punch.punched_at
    records = session.execute(
        select(Attendance).where(Attendance.employee_id == employee.id,
                                 Attendance.check_in_at >= at - attendance.MAX_SESSION - DUPLICATE_WINDOW)
        .order_by(Attendance.check_in_at)
    ).scalars().all()
    for record in records:
        if any(t is not None and abs(t - at) <= DUPLICATE_WINDOW for t in (record.check_in_at, record.check_out_at)):
            punch.result, punch.attendance_id = "duplicate", record.id
            return
    for record in records:
        if record.check_out_at is not None and record.check_in_at < at < record.check_out_at:
            punch.result, punch.attendance_id = "overlap", record.id
            return
    if any(r.check_in_at > at for r in records):
        punch.result = "out_of_order"
        return
    current = attendance.open_record(session, employee.id, at)
    if current is not None:
        attendance.close_record(session, current, at)
        punch.result, punch.attendance_id = "check_out", current.id
        return
    shift = attendance.shift_for_check_in(session, employee.id, at)
    record = Attendance(
        id=new_id(), organization_id=employee.organization_id, employee_id=employee.id,
        shift_id=shift.id if shift else None, check_in_at=at, method="device",
        late_minutes=attendance.late_minutes(shift.start_at, at, settings.ATTENDANCE_GRACE_MINUTES) if shift else 0,
    )
    session.add(record)
    session.flush()  # insert it before the punch points at it: no relationship orders the two
    punch.result, punch.attendance_id = "check_in", record.id


def ingest(session: Session, device: AttendanceDevice, punches: list[Punch], *, source: str) -> dict:
    """Store new punches (repeats are ignored) and apply them in time order. Commits."""
    tz = timeutil.zone(session.get(Branch, device.branch_id).timezone)
    now = timeutil.now()
    oldest = device.created_at - BACKFILL
    counts: Counter = Counter()
    fresh: dict[tuple[str, datetime], Punch] = {}
    for p in punches:
        at = p.local_time.replace(tzinfo=tz).astimezone(UTC)
        if at < oldest:
            counts["too_old"] += 1
            continue
        fresh.setdefault((p.pin, at), p)
    if fresh:
        times = [at for _, at in fresh]
        seen = set(session.execute(
            select(DevicePunch.pin, DevicePunch.punched_at)
            .where(DevicePunch.device_id == device.id, DevicePunch.punched_at >= min(times),
                   DevicePunch.punched_at <= max(times))
        ).all())  # aware UTC datetimes, like the keys
        for key in [k for k in fresh if k in seen]:
            del fresh[key]
            counts["already_received"] += 1
    users = dict(session.execute(
        select(DeviceUser.pin, DeviceUser.employee_id).where(DeviceUser.device_id == device.id)
    ).all())
    employees = {e.id: e for e in session.execute(
        select(Employee).where(Employee.id.in_(set(users.values())))
    ).scalars()} if users else {}
    for (pin, at), p in sorted(fresh.items(), key=lambda item: item[0][1]):
        punch = DevicePunch(organization_id=device.organization_id, device_id=device.id, pin=pin, punched_at=at,
                            status_code=p.status_code, verify_code=p.verify_code, source=source, result="unmapped")
        session.add(punch)
        if at > now + CLOCK_AHEAD:
            punch.result = "clock_ahead"
        else:
            _apply(session, punch, employees.get(users.get(pin)))
        counts[punch.result] += 1
    session.commit()
    return dict(counts)


def import_file(session: Session, ctx: TenantContext, device_id: str, content: bytes) -> dict:
    """A manager uploads the attlog file copied off the device (for a device that cannot reach the server)."""
    ctx = permissions.require(session, ctx, "attendance.import")
    device = get_device(session, ctx, device_id)
    if len(content) > MAX_FILE_BYTES:
        raise InvalidRequest("The file is too large (5 MB at most)", code="file_too_large")
    text = content.decode("utf-8", errors="replace")
    punches, bad = parse_lines(text)
    if not punches:
        raise InvalidRequest("No punches found: choose the attlog.dat file from the device", code="no_punches")
    counts = ingest(session, device, punches, source="file")
    return {"lines": len(punches) + bad, "unreadable": bad, "results": counts}


def list_punches(session: Session, ctx: TenantContext, *, branch_id: str, day: date,
                 device_id: str | None = None) -> list[dict]:
    ctx = permissions.require(session, ctx, "attendance.view")
    branch = load_branch(session, ctx, branch_id)
    start, end = timeutil.day_bounds(day, branch.timezone)
    query = (
        select(DevicePunch, AttendanceDevice.display_name, Employee.full_name)
        .join(AttendanceDevice, AttendanceDevice.id == DevicePunch.device_id)
        .outerjoin(Employee, Employee.id == DevicePunch.employee_id)
        .where(AttendanceDevice.branch_id == branch.id, DevicePunch.punched_at >= start, DevicePunch.punched_at < end)
    )
    if device_id:
        query = query.where(DevicePunch.device_id == device_id)
    return [{
        "id": p.id, "device_id": p.device_id, "device_name": device_name, "pin": p.pin, "punched_at": p.punched_at,
        "employee_id": p.employee_id, "employee_name": employee_name, "result": p.result, "source": p.source,
        "attendance_id": p.attendance_id,
    } for p, device_name, employee_name in session.execute(query.order_by(DevicePunch.punched_at.desc())).all()]


# --------------------------------------------------------------------------- the device's own calls


def device_by_serial(session: Session, serial_number: str | None) -> AttendanceDevice | None:
    if not serial_number:
        return None
    device = session.execute(
        select(AttendanceDevice).where(AttendanceDevice.serial_number == serial_number.strip().upper())
    ).scalar_one_or_none()
    return device if device is not None and device.is_active else None


def address_allowed(device: AttendanceDevice, ip: str | None) -> bool:
    if not device.allowed_ips:
        return True
    try:
        address = ipaddress.ip_address(ip or "")
    except ValueError:
        return False
    return any(address in ipaddress.ip_network(net, strict=False) for net in device.allowed_ips.split(", "))


def seen(session: Session, device: AttendanceDevice, ip: str | None, *, allowed: bool) -> None:
    if allowed:
        device.last_seen_at, device.last_seen_ip = timeutil.now(), ip
    else:
        device.rejected_count += 1
        device.last_rejected_ip = ip
    session.commit()


def handshake(session: Session, device: AttendanceDevice) -> str:
    """Reply to GET /iclock/cdata?options=all: upload attendance only, in real time, from where it left off."""
    tz = timeutil.zone(session.get(Branch, device.branch_id).timezone)
    offset = timeutil.now().astimezone(tz).utcoffset() or timedelta(0)
    hours = offset.total_seconds() / 3600
    return "\n".join([
        f"GET OPTION FROM: {device.serial_number}",
        f"ATTLOGStamp={device.attlog_stamp or 'None'}",
        "OPERLOGStamp=9999",
        "ATTPHOTOStamp=None",
        "ErrorDelay=60",
        "Delay=10",
        "TransTimes=00:00;14:05",
        "TransInterval=1",
        "TransFlag=TransData AttLog",
        f"TimeZone={int(hours) if hours == int(hours) else hours}",
        "Realtime=1",
        "Encrypt=None",
    ]) + "\n"


def receive(session: Session, device: AttendanceDevice, *, table: str | None, stamp: str | None, body: str) -> dict:
    """POST /iclock/cdata: ATTLOG lines are punches; other tables (user changes, photos) are acknowledged."""
    if (table or "").upper() != "ATTLOG":
        return {}
    punches, bad = parse_lines(body)
    counts = ingest(session, device, punches, source="push") if punches else {}
    if bad:
        counts["unreadable"] = bad
    if stamp and re.fullmatch(r"\d{1,32}", stamp):
        device.attlog_stamp = stamp
        session.commit()
    return counts


def status(session: Session, ctx: TenantContext) -> dict:
    """For the attendance screen: devices with no contact for a while, PINs nobody is linked to."""
    ctx = permissions.require(session, ctx, "attendance.view")
    devices = list_devices(session, ctx)
    quiet_after = timeutil.now() - timedelta(hours=1)
    unmapped = defaultdict(int)
    for device_id, n in session.execute(
        select(DevicePunch.device_id, func.count()).where(
            DevicePunch.device_id.in_([d.id for d in devices]), DevicePunch.result == "unmapped")
        .group_by(DevicePunch.device_id)
    ).all():
        unmapped[device_id] = n
    return {"devices": [{
        **device_out(d),
        "quiet": d.is_active and (d.last_seen_at is None or d.last_seen_at < quiet_after),
        "unmapped_punches": unmapped[d.id],
    } for d in devices]}
