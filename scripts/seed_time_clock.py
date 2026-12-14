"""Demo time clock: a fingerprint device, user numbers, shifts for the last four days and their punches.

    python scripts/seed_time_clock.py      # adds to an existing demo database (seed_demo.py calls it too)

Skipped if the spa already has a time clock. Punches go in through the same code as the device's own
upload (devices.ingest), so pairing, late / early minutes and the odd cases are the real logic: one day
off without notice, a forgotten check-out, a double press, and a doctor whose number is not linked yet.
"""

from __future__ import annotations

import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.models import AttendanceDevice, Branch, Employee, Membership  # noqa: E402
from spa.services import devices, shifts  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

VN = ZoneInfo("Asia/Ho_Chi_Minh")
# Same pattern as the shifts seed_demo.py plans from today on.
PLAN = {"Hoa": [(9, 18)], "Mai": [(12, 21)], "Ngọc": [(9, 17)], "BS. Minh": [(8, 12), (14, 19)], "Thảo": [(8, 17)]}
PINS = {"Hoa": "1", "Mai": "2", "Ngọc": "3", "Thảo": "5"}  # BS. Minh is "4" on the device, not linked yet


def add_time_clock_demo(session, owner, today: date) -> bool:
    if session.execute(select(AttendanceDevice.id).where(AttendanceDevice.organization_id == owner.organization_id)).first():
        return False
    branch = session.execute(select(Branch).where(Branch.organization_id == owner.organization_id)
                             .order_by(Branch.created_at)).scalars().first()
    staff = {e.full_name: e for e in session.execute(
        select(Employee).where(Employee.organization_id == owner.organization_id, Employee.branch_id == branch.id)
    ).scalars()}
    at = lambda day, hour, minute=0: datetime.combine(day, datetime.min.time(), VN).replace(hour=hour, minute=minute)  # noqa: E731

    past = [today - timedelta(days=n) for n in (4, 3, 2, 1)]
    shifts.create_shifts(session, owner, [
        {"employee_id": staff[name].id, "start_at": at(day, start), "end_at": at(day, end)}
        for day in past for name, blocks in PLAN.items() if name in staff for start, end in blocks
    ])

    device = devices.create_device(session, owner, branch_id=branch.id, serial_number="DEMO7230160047",
                                   display_name="Máy vân tay quầy lễ tân")
    for name, pin in PINS.items():
        if name in staff:
            devices.set_user(session, owner, device.id, pin=pin, employee_id=staff[name].id)

    rng = random.Random(7230)
    now = timeutil.now().astimezone(VN).replace(tzinfo=None)
    punches: list[devices.Punch] = []

    def punch(name: str, when: datetime, seconds: int | None = None) -> None:
        when = when.replace(tzinfo=None, second=rng.randint(0, 59) if seconds is None else seconds)
        if when <= now:
            punches.append(devices.Punch(pin=PINS.get(name, "4"), local_time=when, status_code=255, verify_code=1))

    for day in past + [today]:
        for name, blocks in PLAN.items():
            if name not in staff:
                continue
            if name == "Ngọc" and day == past[2]:
                continue  # off without notice: shows as absent
            for start, end in blocks:
                arrive = at(day, start) + timedelta(minutes=rng.choice([-14, -9, -6, -3, -1, 2, 4, 11, 17]))
                leave = at(day, end) + timedelta(minutes=rng.choice([-25, -3, 2, 6, 12, 20]))
                punch(name, arrive)
                if name == "Hoa" and day == past[3]:
                    punch(name, arrive + timedelta(seconds=40), seconds=59)  # pressed twice
                if name == "Mai" and day == past[1]:
                    continue  # forgot to punch out
                punch(name, leave)
    devices.ingest(session, device, punches, source="push")
    device.last_seen_at = timeutil.now() - timedelta(minutes=1)
    device.last_seen_ip = "113.161.10.20"
    session.commit()
    return True


def main() -> None:
    session = SessionLocal()
    owner_membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    if owner_membership is None:
        print("No spa yet: run scripts/seed_demo.py first.")
        return
    owner = resolve_context(session, owner_membership.user_id, owner_membership.organization_id)
    if add_time_clock_demo(session, owner, datetime.now(VN).date()):
        print("Demo time clock, four days of shifts and their punches added.")
    else:
        print("A time clock already exists; skipped.")


if __name__ == "__main__":
    main()
